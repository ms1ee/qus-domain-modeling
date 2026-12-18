"""Proxy server: coordinates sessions, permissions, storage replicas and queues."""
import hmac
import os
import re
import shutil

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    MAX_FILE_BYTES,
    SERVERS_DIR,
    ensure_layout,
    load_system_config,
    load_users,
    now_iso,
)
from distributed_fs.errors import FSError, LockBusyError
from distributed_fs.filelock import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.opqueue import complete, enqueue
from distributed_fs.permissions import (
    check_access,
    get_level,
    is_allowed,
    remove_level,
    set_level,
    validate_level,
)
from distributed_fs.session import create_session, get_session, list_sessions, remove_session
from distributed_fs.storage import StorageCluster, load_index, sha256_of, update_index

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_BUSY_MESSAGE = "File is being written by another process. Please retry later."


def check_file_name(name):
    if not name or not _NAME_RE.match(name) or ".." in name:
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")


class Proxy:
    def __init__(self):
        ensure_layout()
        cfg = load_system_config()
        servers = [str(sid) for sid in cfg["storage_servers"]]
        self.system_config = {
            "cache_size": int(cfg["cache_capacity"]),
            "max_clients": int(cfg["max_clients"]),
            "operation_timeout": int(cfg["operation_timeout"]),
            "storage_servers": servers,
            "storage_server_count": len(servers),
        }
        self.cluster = StorageCluster(servers)

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        user = load_users().get(username)
        stored = str(user.get("password", "")) if isinstance(user, dict) else ""
        if user is None or not hmac.compare_digest(stored.encode("utf-8"),
                                                   str(password).encode("utf-8")):
            log_operation(username, "LOGIN_FAILED", result="FAILED")
            raise FSError("Invalid username or password.")
        client_id = f"client_{os.getpid()}"
        session_id = create_session(username, client_id, self.system_config["max_clients"])
        if session_id is None:
            log_operation(username, "LOGIN_REJECTED", result="MAX_CLIENTS")
            raise FSError("Maximum number of clients reached.")
        log_operation(username, "LOGIN_SUCCESS", result="SUCCESS")
        return session_id

    def logout(self, session_id):
        session = get_session(session_id)
        if session is None:
            return
        remove_session(session_id)
        log_operation(session["username"], "LOGOUT", result="SUCCESS")

    def _require_session(self, session_id):
        session = get_session(session_id)
        if session is None:
            raise FSError("Please login first.")
        return session

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _resolve(self, username, file_name):
        """Return (file_id, metadata) for the user's own file, else another user's."""
        index = load_index()
        own_id = f"{username}_{file_name}"
        if own_id in index:
            return own_id, index[own_id]
        for file_id in sorted(index):
            if index[file_id].get("file_name") == file_name:
                return file_id, index[file_id]
        raise FSError("File not found.")

    def _heal_nodes(self):
        restored = self.cluster.heal_nodes()
        if restored:
            log_operation("system", "RECOVER_NODE", result="RESTORED:" + ",".join(restored))
        return restored

    def _find_good(self, file_id, meta):
        for server in self.cluster.servers:
            content = server.read(meta["owner"], file_id)
            if content is not None and sha256_of(content) == meta.get("checksum"):
                return content
        return None

    def _replica_status(self, file_id, meta):
        result = {}
        for server in self.cluster.servers:
            if not server.is_healthy():
                result[server.server_id] = "UNAVAILABLE"
                continue
            content = server.read(meta["owner"], file_id)
            if content is None:
                result[server.server_id] = "MISSING"
            elif sha256_of(content) != meta.get("checksum"):
                result[server.server_id] = "CORRUPTED"
            else:
                result[server.server_id] = "OK"
        return result

    def _repair(self, file_id, meta):
        """Restore every replica from an intact copy. Caller must hold the file lock."""
        good = self._find_good(file_id, meta)
        if good is None:
            return []
        repaired = []
        for server in self.cluster.servers:
            if not server.is_healthy():
                try:
                    server.ensure_directory()
                except OSError:
                    continue
            if server.read(meta["owner"], file_id) != good:
                try:
                    server.write(meta["owner"], file_id, good)
                    repaired.append(server.server_id)
                except OSError:
                    pass
        if repaired:
            log_operation("system", "RECOVER_REPLICA", file_id,
                          result="RECOVERED:" + ",".join(repaired))
        return repaired

    def _try_repair(self, file_id, meta):
        try:
            with FileLock(f"file_{file_id}"):
                return self._repair(file_id, meta)
        except LockBusyError:
            return []

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        username = session["username"]
        check_file_name(file_name)
        validate_level(permission)
        file_id = f"{username}_{file_name}"
        with FileLock(f"file_{file_id}"):
            if file_id in load_index():
                raise FSError("File already exists.")
            self._heal_nodes()
            targets = self.cluster.healthy_servers()
            if not targets:
                raise FSError("No storage server is available.")
            for server in targets:
                server.write(username, file_id, "")
            stamp = now_iso()
            meta = {
                "owner": username,
                "file_name": file_name,
                "created_at": stamp,
                "updated_at": stamp,
                "size": 0,
                "checksum": sha256_of(""),
            }
            set_level(file_id, permission)
            update_index(lambda index: index.__setitem__(file_id, meta))
        log_operation(username, "CREATE_FILE", file_id, permission, "GRANTED", "SUCCESS")

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        username = session["username"]
        check_file_name(file_name)
        file_id, meta = self._resolve(username, file_name)
        check_access(username, file_id, meta["owner"], "read")
        statuses = self._replica_status(file_id, meta)
        if any(state != "OK" for state in statuses.values()):
            self._try_repair(file_id, meta)
        content = self._find_good(file_id, meta)
        if content is None:
            raise FSError("No intact replica available for this file.")
        log_operation(username, "READ_FILE", file_id, get_level(file_id), "GRANTED", "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        username = session["username"]
        check_file_name(file_name)
        file_id, meta = self._resolve(username, file_name)
        check_access(username, file_id, meta["owner"], "write")
        size = len(content.encode("utf-8"))
        if size > MAX_FILE_BYTES:
            raise FSError("File exceeds the 500KB size limit.")
        lock = FileLock(f"file_{file_id}", wait=False)
        if not lock.acquire():
            raise FSError(_BUSY_MESSAGE)
        try:
            entry_id = enqueue(file_id, session["client_id"], "WRITE_FILE")
            try:
                self._heal_nodes()
                targets = self.cluster.healthy_servers()
                if not targets:
                    raise FSError("No storage server is available.")
                for server in targets:
                    server.write(meta["owner"], file_id, content)
                checksum = sha256_of(content)
                stamp = now_iso()

                def mutate(index):
                    entry = index.get(file_id)
                    if entry is None:
                        raise FSError("File not found.")
                    entry.update(size=size, checksum=checksum, updated_at=stamp)

                update_index(mutate)
            finally:
                complete(file_id, entry_id)
        finally:
            lock.release()
        log_operation(username, "WRITE_FILE", file_id, get_level(file_id), "GRANTED", "SUCCESS")

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        username = session["username"]
        check_file_name(file_name)
        file_id, meta = self._resolve(username, file_name)
        check_access(username, file_id, meta["owner"], "delete")
        lock = FileLock(f"file_{file_id}", wait=False)
        if not lock.acquire():
            raise FSError(_BUSY_MESSAGE)
        try:
            entry_id = enqueue(file_id, session["client_id"], "DELETE_FILE")
            try:
                for server in self.cluster.servers:
                    server.remove(meta["owner"], file_id)
                update_index(lambda index: index.pop(file_id, None))
                remove_level(file_id)
            finally:
                complete(file_id, entry_id)
        finally:
            lock.release()
        log_operation(username, "DELETE_FILE", file_id, "-", "GRANTED", "SUCCESS")

    def search(self, session_id, keyword):
        session = self._require_session(session_id)
        username = session["username"]
        index = load_index()
        found = {}
        for server in self.cluster.servers:
            for file_id in server.list_file_ids():
                if keyword.lower() in file_id.lower():
                    found.setdefault(file_id, []).append(server.server_id)
        results = []
        for file_id in sorted(found):
            meta = index.get(file_id)
            if meta is None:
                continue
            level = get_level(file_id)
            if not is_allowed(username, meta["owner"], level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": level,
                "locations": sorted(found[file_id]),
            })
        log_operation(username, "SEARCH_FILE", keyword, result=f"{len(results)} matches")
        return results

    def list_files(self, session_id, target_user=None):
        session = self._require_session(session_id)
        username = session["username"]
        owner = target_user or username
        index = load_index()
        results = []
        for file_id in sorted(index):
            meta = index[file_id]
            if meta.get("owner") != owner:
                continue
            level = get_level(file_id)
            if not is_allowed(username, owner, level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": owner,
                "permission": level,
                "size": meta.get("size", 0),
                "replicas": self._replica_status(file_id, meta),
            })
        log_operation(username, "LIST_FILES", owner, result=f"{len(results)} files")
        return results

    def integrity(self):
        """Check every replica of every file, repairing where possible."""
        index = load_index()
        report = []
        for file_id in sorted(index):
            meta = index[file_id]
            statuses = self._replica_status(file_id, meta)
            if all(state == "OK" for state in statuses.values()):
                verdict = "CONSISTENT"
            else:
                repaired = self._try_repair(file_id, meta)
                statuses = self._replica_status(file_id, meta)
                if all(state == "OK" for state in statuses.values()):
                    verdict = "RECOVERED" if repaired else "CONSISTENT"
                elif self._find_good(file_id, meta) is None:
                    verdict = "UNRECOVERABLE"
                else:
                    verdict = "DEGRADED"
            log_operation("system", "INTEGRITY_CHECK", file_id, result=verdict)
            report.append({"file_id": file_id, "verdict": verdict, "replicas": statuses})
        return report

    def status(self):
        health = self.cluster.health_report()
        index = load_index()
        servers = {}
        for server in self.cluster.servers:
            servers[server.server_id] = {
                "healthy": health[server.server_id],
                "file_count": len(server.list_file_ids()),
            }
        distribution = {}
        for file_id in sorted(index):
            meta = index[file_id]
            distribution[file_id] = [
                server.server_id
                for server in self.cluster.servers
                if server.is_healthy() and server.exists(meta["owner"], file_id)
            ]
        active = [
            {"session_id": sid, "client_id": info.get("client_id"), "username": info.get("username")}
            for sid, info in sorted(list_sessions().items())
        ]
        return {
            "active_sessions": active,
            "max_clients": self.system_config["max_clients"],
            "servers": servers,
            "distribution": distribution,
        }

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                path = os.path.join(base, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_layout()
