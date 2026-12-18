"""Proxy server: authenticates users, enforces permissions and coordinates storage."""

import os
import re
import shutil
import time
from contextlib import contextmanager

from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.permissions import PermissionStore
from distributed_fs.session import SessionManager
from distributed_fs.settings import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    initialize_layout,
    load_system_config,
)
from distributed_fs.storage import (
    STATUS_OK,
    STATUS_REPAIRED,
    MetadataStore,
    ReplicaManager,
    StorageCluster,
    checksum,
)

BUSY_MESSAGE = "File is being written by another process, please retry later."
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_name(file_name):
    if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
        raise DFSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 characters).")
    return file_name


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        initialize_layout()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))
        self.server_ids = [str(s) for s in self.system_config.get("storage_servers", ["server1", "server2"])]
        self.cluster = StorageCluster(self.server_ids)
        self.replicas = ReplicaManager(self.cluster, self.system_config.get("replica_count", 2))
        self.metadata = MetadataStore(self.timeout)
        self.permissions = PermissionStore(self.timeout)
        self.sessions = SessionManager(int(self.system_config.get("max_clients", 3)), self.timeout)
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise DFSError("Please login first.")
        return session

    def _resolve(self, username, file_name):
        """Map a user-supplied name to a file ID (own file first, then others)."""
        validate_name(file_name)
        meta = self.metadata.all()
        own = f"{username}_{file_name}"
        if own in meta:
            return own
        if file_name in meta:
            return file_name
        candidates = sorted(fid for fid, rec in meta.items() if isinstance(rec, dict) and rec.get("name") == file_name)
        return candidates[0] if candidates else None

    def _acquire(self, file_id, exclusive):
        lock = FileLock(f"file_{file_id}", exclusive=exclusive, wait=1.0, stale_after=self.timeout)
        if not lock.acquire():
            raise DFSError(BUSY_MESSAGE)
        return lock

    @contextmanager
    def _file_lock(self, file_id, exclusive=True):
        lock = self._acquire(file_id, exclusive)
        try:
            yield lock
        finally:
            lock.release()

    def _check(self, username, file_id, operation):
        meta = self.metadata.get(file_id) or {}
        owner = meta.get("owner", file_id.split("_", 1)[0])
        if not self.permissions.check(username, owner, file_id, operation):
            raise DFSError("Permission denied.")

    def _distribution(self, file_id, meta):
        states = self.replicas.inspect(meta.get("owner"), file_id, meta.get("checksum"))
        return {sid: status for sid, (status, _) in states.items()}

    def _run(self, session, operation, target, action):
        """Queue the operation, execute it, and record the outcome in the log."""
        user = session["username"]
        ticket = self.queue.enqueue(session["client_id"], operation, target)
        try:
            result = action()
        except DFSError as exc:
            self.queue.complete(ticket, "failed")
            log_operation(user, operation, target, "FAILURE", str(exc))
            raise
        except OSError as exc:
            self.queue.complete(ticket, "failed")
            log_operation(user, operation, target, "FAILURE", str(exc))
            raise DFSError(f"I/O error: {exc}") from exc
        self.queue.complete(ticket, "done")
        log_operation(user, operation, target, "SUCCESS")
        return result

    # --------------------------------------------------------- session methods

    def login(self, username, password):
        return self.sessions.login(username, password)

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise DFSError("Not logged in.")
        self.sessions.logout(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS", f"client_id={session['client_id']}")
        return "Logged out."

    # ------------------------------------------------------------ file methods

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise DFSError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = f"{user}_{file_name}"
        return self._run(session, "CREATE_FILE", file_id,
                         lambda: self._do_create(user, file_id, file_name, permission))

    def _do_create(self, user, file_id, file_name, permission):
        with self._file_lock(file_id, True):
            if self.metadata.get(file_id) is not None:
                raise DFSError("File already exists.")
            data = b""
            written = self.replicas.store(user, file_id, data)
            now = _now()
            self.metadata.update(file_id, {
                "file_id": file_id,
                "owner": user,
                "name": file_name,
                "created": now,
                "modified": now,
                "size": len(data),
                "checksum": checksum(data),
                "replicas": written,
            })
            self.permissions.set(file_id, permission)
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id = self._resolve(user, file_name)
        if file_id is None:
            raise DFSError("File not found.")
        return self._run(session, "READ_FILE", file_id, lambda: self._do_read(user, file_id))

    def _do_read(self, user, file_id):
        self._check(user, file_id, "read")
        with self._file_lock(file_id, exclusive=False):
            meta = self.metadata.get(file_id)
            if meta is None:
                raise DFSError("File not found.")
            _, good, repaired = self.replicas.check_and_repair(meta.get("owner"), file_id, meta.get("checksum"))
            if good is None:
                raise DFSError("No valid replica available.")
            if repaired:
                log_operation(user, "REPLICA_RECOVERY", file_id, "SUCCESS", "repaired=" + ",".join(repaired))
        return good.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        if not isinstance(content, str):
            content = str(content)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise DFSError("File exceeds the 500KB size limit.")
        file_id = self._resolve(user, file_name)
        if file_id is None:
            raise DFSError("File not found.")
        return self._run(session, "WRITE_FILE", file_id, lambda: self._do_write(user, file_id, data))

    def _do_write(self, user, file_id, data):
        self._check(user, file_id, "write")
        with self._file_lock(file_id, True):
            meta = self.metadata.get(file_id)
            if meta is None:
                raise DFSError("File not found.")
            written = self.replicas.store(meta["owner"], file_id, data)
            meta.update(size=len(data), checksum=checksum(data), modified=_now(), replicas=written)
            self.metadata.update(file_id, meta)
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id = self._resolve(user, file_name)
        if file_id is None:
            raise DFSError("File not found.")
        return self._run(session, "DELETE_FILE", file_id, lambda: self._do_delete(user, file_id))

    def _do_delete(self, user, file_id):
        self._check(user, file_id, "delete")
        with self._file_lock(file_id, True):
            meta = self.metadata.get(file_id)
            if meta is None:
                raise DFSError("File not found.")
            self.replicas.remove(meta.get("owner"), file_id)
            self.metadata.update(file_id, None)
            self.permissions.remove(file_id)
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        if not keyword:
            raise DFSError("A keyword is required.")
        needle = keyword.lower()

        def action():
            locations = {}
            for server_id, _owner, name in self.cluster.scan():
                if needle in name.lower():
                    locations.setdefault(name, []).append(server_id)
            meta = self.metadata.all()
            results = []
            for file_id in sorted(locations):
                record = meta.get(file_id, {}) if isinstance(meta.get(file_id), dict) else {}
                results.append({
                    "file_id": file_id,
                    "owner": record.get("owner", file_id.split("_", 1)[0]),
                    "name": record.get("name", file_id),
                    "servers": sorted(locations[file_id]),
                })
            return results

        return self._run(session, "SEARCH_FILE", keyword, action)

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        target = owner or session["username"]

        def action():
            rows = []
            for file_id, meta in sorted(self.metadata.all().items()):
                if not isinstance(meta, dict) or meta.get("owner") != target:
                    continue
                rows.append({
                    "file_id": file_id,
                    "name": meta.get("name", file_id),
                    "owner": target,
                    "permission": self.permissions.get(file_id) or "unknown",
                    "size": meta.get("size", 0),
                    "distribution": self._distribution(file_id, meta),
                })
            return rows

        return self._run(session, "LIST_FILES", target, action)

    def integrity_check(self, session_id):
        session = self._session(session_id)

        def action():
            report = []
            for file_id, meta in sorted(self.metadata.all().items()):
                if not isinstance(meta, dict):
                    continue
                owner = meta.get("owner")
                try:
                    lock = self._acquire(file_id, True)
                except DFSError:
                    report.append({"file_id": file_id, "owner": owner, "consistent": False,
                                   "replicas": {}, "note": "busy"})
                    continue
                try:
                    states, good, repaired = self.replicas.check_and_repair(owner, file_id, meta.get("checksum"))
                finally:
                    lock.release()
                consistent = good is not None and all(
                    st in (STATUS_OK, STATUS_REPAIRED) for st in states.values())
                note = ""
                if good is None:
                    note = "no valid replica (data lost)"
                if repaired:
                    log_operation(session["username"], "REPLICA_RECOVERY", file_id, "SUCCESS",
                                  "repaired=" + ",".join(repaired))
                report.append({"file_id": file_id, "owner": owner, "consistent": consistent,
                               "replicas": states, "note": note})
            return report

        return self._run(session, "INTEGRITY_CHECK", "all", action)

    # ------------------------------------------------------------ system methods

    def status(self):
        servers = {sid: ("ONLINE" if self.cluster.is_online(sid) else "OFFLINE") for sid in self.server_ids}
        distribution = {sid: 0 for sid in self.server_ids}
        for server_id, _owner, _name in self.cluster.scan():
            distribution[server_id] = distribution.get(server_id, 0) + 1
        active = [
            {
                "client_id": rec.get("client_id"),
                "username": rec.get("username"),
                "session_id": str(rec.get("session_id", ""))[:8],
                "login_time": rec.get("login_time"),
            }
            for rec in self.sessions.active_sessions()
        ]
        return {
            "active_clients": active,
            "storage_servers": servers,
            "file_distribution": distribution,
            "file_count": len(self.metadata.all()),
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.server_ids),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config.get("cache_size", 5)),
            "operation_timeout": self.timeout,
            "max_file_size": self.max_file_size,
        }

    def init(self):
        initialize_layout()
        return "System initialized."

    def cleanup(self):
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                path = os.path.join(base, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        initialize_layout()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
        return "System cleaned up."


# Imported last to keep the module dependency graph simple for readers.
from distributed_fs.logger import log_permission_check  # noqa: E402,F401
