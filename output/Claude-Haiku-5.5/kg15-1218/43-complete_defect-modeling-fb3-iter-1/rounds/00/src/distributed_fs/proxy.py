"""Proxy server: login/session management, permission checks, replication,
recovery, integrity checks and system management."""

import os
import re
import shutil

from distributed_fs.auth import SessionStore, UserStore
from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.logger import operation_log
from distributed_fs.metadata import MetadataStore
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    MAX_FILE_SIZE,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    default_system_config,
    ensure_base_dirs,
)
from distributed_fs.storage import (
    HEALTHY,
    REPLICA_CORRUPT,
    REPLICA_MISSING,
    REPLICA_OK,
    REPLICA_UNAVAILABLE,
    StorageCluster,
)
from distributed_fs.util import now_str, read_json, sha256_bytes, write_json_atomic

NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
BUSY_MESSAGE = "File is being written by another process, please retry later."
ACCESS_OPERATIONS = ("read", "write", "delete")


def _load_system_config():
    if not os.path.isfile(SYSTEM_CONFIG_FILE):
        write_json_atomic(SYSTEM_CONFIG_FILE, default_system_config())
    config = default_system_config()
    stored = read_json(SYSTEM_CONFIG_FILE, {})
    if isinstance(stored, dict):
        config.update(stored)
    config["cache_size"] = int(config["cache_size"])
    config["max_clients"] = int(config["max_clients"])
    config["operation_timeout"] = int(config["operation_timeout"])
    return config


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        self.system_config = _load_system_config()
        self.timeout = self.system_config["operation_timeout"]
        self.users = UserStore()
        self.sessions = SessionStore(self.timeout)
        self.storage = StorageCluster()
        self.metadata = MetadataStore(self.timeout)
        self.queue = OperationQueue()
        self.logger = operation_log

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        session = self.sessions.find(session_id)
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    @staticmethod
    def _allowed(user, owner, level, operation):
        if user == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return operation in ("read", "write")
        if level == "readonly":
            return operation == "read"
        return False  # private: owner only

    def _verify(self, user, key, entry, operation):
        level = entry.get("permission")
        allowed = self._allowed(user, entry.get("owner"), level, operation)
        self.logger.log(user, f"PERMISSION_CHECK:{operation.upper()}", key, level,
                        "GRANTED" if allowed else "DENIED")
        if not allowed:
            raise FSError("Permission denied.")

    @staticmethod
    def _check_name(file_name):
        if not NAME_PATTERN.match(file_name or ""):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 chars).")

    @staticmethod
    def _resolve(user, file_name, files):
        """Own file first; otherwise another user's file of the same name."""
        key = f"{user}_{file_name}"
        if key in files:
            return key
        for candidate in sorted(files):
            if files[candidate].get("name") == file_name:
                return candidate
        raise FSError("File not found.")

    def _lock_file(self, key):
        lock = ResourceLock(f"file_{key}", self.timeout)
        if not lock.try_acquire():
            raise FSError(BUSY_MESSAGE)
        return lock

    def _run(self, session, operation, target, fn, queued=False):
        """Run an operation, record failures in the log and maintain queue files."""
        user = session["username"]
        queue_path = self.queue.enqueue(session["client_id"], operation, target) if queued else None
        try:
            result = fn()
        except FSError as exc:
            self.logger.log(user, operation, target, "-", f"FAILED: {exc.message}")
            if queue_path:
                self.queue.complete(queue_path, 1, exc.message)
            raise
        if queue_path:
            self.queue.complete(queue_path, 0, "OK")
        return result

    def _inspect(self, key, entry):
        """Check every replica. Returns (good_bytes_or_None, {server: status})."""
        statuses = {}
        good = None
        owner = entry.get("owner")
        for srv in self.storage.servers:
            if srv.health() != HEALTHY:
                statuses[srv.name] = REPLICA_UNAVAILABLE
                continue
            if not os.path.isfile(srv.replica_path(owner, key)):
                statuses[srv.name] = REPLICA_MISSING
                continue
            data = srv.read_bytes(owner, key)
            if data is None:
                statuses[srv.name] = REPLICA_UNAVAILABLE
            elif sha256_bytes(data) == entry.get("sha256"):
                statuses[srv.name] = REPLICA_OK
                if good is None:
                    good = data
            else:
                statuses[srv.name] = REPLICA_CORRUPT
        return good, statuses

    def _repair(self, key, entry, good, statuses):
        """Recover bad or missing replicas from a good copy. Returns updated statuses."""
        lock = ResourceLock(f"file_{key}", self.timeout)
        if not lock.try_acquire():
            return statuses
        try:
            updated = dict(statuses)
            for srv in self.storage.servers:
                if updated.get(srv.name) == REPLICA_OK or srv.health() != HEALTHY:
                    continue
                try:
                    srv.write_bytes(entry["owner"], key, good)
                    updated[srv.name] = REPLICA_OK
                    self.logger.log("system", "RECOVER_FILE", key, entry.get("permission"),
                                    f"SUCCESS replica={srv.name}")
                except OSError:
                    pass
            try:
                with self.metadata.transaction() as meta:
                    if key in meta["files"]:
                        meta["files"][key]["replicas"] = updated
            except FSError:
                pass
            return updated
        finally:
            lock.release()

    # --------------------------------------------------------- session control

    def login(self, username, password, client_id):
        if not self.users.verify(username, password):
            self.logger.log(username, "LOGIN_FAILED", "-", "-", "FAILED: invalid credentials")
            raise FSError("Login failed: invalid username or password.")
        try:
            session = self.sessions.open(username, client_id, int(self.system_config["max_clients"]))
        except FSError as exc:
            self.logger.log(username, "LOGIN_FAILED", "-", "-", f"FAILED: {exc.message}")
            raise
        self.logger.log(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session["session_id"]

    def logout(self, session_id):
        session = self.sessions.close(session_id)
        if session:
            self.logger.log(session.get("username"), "LOGOUT", "-", "-", "SUCCESS")
        return session is not None

    # ------------------------------------------------------------ file access

    def check_access(self, session_id, file_name, operation="read"):
        """Verify permission and return metadata (including the content hash)."""
        if operation not in ACCESS_OPERATIONS:
            raise FSError("Invalid operation.")
        session = self._session(session_id)
        user = session["username"]

        def run():
            files = self.metadata.snapshot()["files"]
            key = self._resolve(user, file_name, files)
            entry = files[key]
            self._verify(user, key, entry, operation)
            return {
                "key": key,
                "owner": entry["owner"],
                "permission": entry["permission"],
                "sha256": entry.get("sha256"),
            }

        return self._run(session, "CHECK_ACCESS", file_name, run)

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        return self._run(session, "CREATE_FILE", file_name,
                         lambda: self._do_create(user, file_name, permission), queued=True)

    def _do_create(self, user, file_name, permission):
        self._check_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        key = f"{user}_{file_name}"
        lock = self._lock_file(key)
        try:
            with self.metadata.transaction() as meta:
                files = meta["files"]
                if key in files:
                    raise FSError("File already exists.")
                replicas = {}
                for srv in self.storage.servers:
                    try:
                        srv.write_bytes(user, key, b"")
                        replicas[srv.name] = REPLICA_OK
                    except OSError:
                        replicas[srv.name] = REPLICA_UNAVAILABLE
                if REPLICA_OK not in replicas.values():
                    raise FSError("No storage server is available.")
                stamp = now_str()
                files[key] = {
                    "name": file_name,
                    "owner": user,
                    "permission": permission,
                    "size": 0,
                    "created": stamp,
                    "modified": stamp,
                    "sha256": sha256_bytes(b""),
                    "replicas": replicas,
                }
        finally:
            lock.release()
        self.logger.log(user, "CREATE_FILE", key, permission, "SUCCESS")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        return self._run(session, "READ_FILE", file_name, lambda: self._do_read(user, file_name))

    def _do_read(self, user, file_name):
        files = self.metadata.snapshot()["files"]
        key = self._resolve(user, file_name, files)
        entry = files[key]
        self._verify(user, key, entry, "read")
        good, statuses = self._inspect(key, entry)
        if good is None:
            raise FSError("File content is unavailable on all replicas.")
        if any(state != REPLICA_OK for state in statuses.values()):
            self._repair(key, entry, good, statuses)
        self.logger.log(user, "READ_FILE", key, entry["permission"], "SUCCESS")
        return good.decode("utf-8")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        return self._run(session, "WRITE_FILE", file_name,
                         lambda: self._do_write(user, file_name, content), queued=True)

    def _do_write(self, user, file_name, content):
        data = content.encode("utf-8")
        if len(data) > MAX_FILE_SIZE:
            raise FSError("File exceeds the 500KB size limit.")
        files = self.metadata.snapshot()["files"]
        key = self._resolve(user, file_name, files)
        entry = files[key]
        self._verify(user, key, entry, "write")
        lock = self._lock_file(key)
        try:
            owner = entry["owner"]
            written = {}
            for srv in self.storage.servers:
                try:
                    srv.write_bytes(owner, key, data)
                    written[srv.name] = REPLICA_OK
                except OSError:
                    written[srv.name] = REPLICA_UNAVAILABLE
            if REPLICA_OK not in written.values():
                raise FSError("No storage server is available.")
            with self.metadata.transaction() as meta:
                current = meta["files"].get(key)
                if current is None:
                    raise FSError("File not found.")
                current.update(size=len(data), sha256=sha256_bytes(data),
                               modified=now_str(), replicas=written)
        finally:
            lock.release()
        self.logger.log(user, "WRITE_FILE", key, entry["permission"], "SUCCESS")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        return self._run(session, "DELETE_FILE", file_name,
                         lambda: self._do_delete(user, file_name), queued=True)

    def _do_delete(self, user, file_name):
        files = self.metadata.snapshot()["files"]
        key = self._resolve(user, file_name, files)
        entry = files[key]
        self._verify(user, key, entry, "delete")
        lock = self._lock_file(key)
        try:
            for srv in self.storage.servers:
                try:
                    srv.delete(entry["owner"], key)
                except OSError:
                    pass
            with self.metadata.transaction() as meta:
                meta["files"].pop(key, None)
        finally:
            lock.release()
        self.logger.log(user, "DELETE_FILE", key, entry["permission"], "SUCCESS")
        return "File deleted successfully."

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]

        def run():
            files = self.metadata.snapshot()["files"]
            needle = keyword.lower()
            results = []
            for key in sorted(files):
                entry = files[key]
                if needle not in entry.get("name", "").lower():
                    continue
                if not self._allowed(user, entry["owner"], entry["permission"], "read"):
                    continue
                locations = [srv.name for srv in self.storage.servers if srv.exists(entry["owner"], key)]
                results.append({
                    "key": key,
                    "name": entry["name"],
                    "owner": entry["owner"],
                    "permission": entry["permission"],
                    "locations": locations,
                })
            self.logger.log(user, "SEARCH_FILES", keyword, "-", f"SUCCESS matches={len(results)}")
            return results

        return self._run(session, "SEARCH_FILES", keyword, run)

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user

        def run():
            files = self.metadata.snapshot()["files"]
            rows = []
            for key in sorted(files):
                entry = files[key]
                if entry.get("owner") != target:
                    continue
                if not self._allowed(user, entry["owner"], entry["permission"], "read"):
                    continue
                distribution = {}
                for srv in self.storage.servers:
                    if srv.health() != HEALTHY:
                        distribution[srv.name] = REPLICA_UNAVAILABLE
                    elif srv.exists(entry["owner"], key):
                        distribution[srv.name] = REPLICA_OK
                    else:
                        distribution[srv.name] = REPLICA_MISSING
                rows.append({
                    "key": key,
                    "name": entry["name"],
                    "owner": entry["owner"],
                    "permission": entry["permission"],
                    "size": entry.get("size", 0),
                    "distribution": distribution,
                })
            self.logger.log(user, "LIST_FILES", target, "-", f"SUCCESS count={len(rows)}")
            return rows

        return self._run(session, "LIST_FILES", target, run)

    # ------------------------------------------------------ system operations

    def integrity(self):
        """Check existence and content of every replica of every file; recover where possible."""
        report = []
        files = self.metadata.snapshot()["files"]
        for key in sorted(files):
            entry = files[key]
            good, statuses = self._inspect(key, entry)
            action = "NONE"
            if good is None:
                consistency = "LOST"
            else:
                if any(state != REPLICA_OK for state in statuses.values()):
                    repaired = self._repair(key, entry, good, statuses)
                    if any(repaired[n] == REPLICA_OK and statuses[n] != REPLICA_OK for n in statuses):
                        action = "RECOVERED"
                    statuses = repaired
                consistency = "CONSISTENT" if all(s == REPLICA_OK for s in statuses.values()) else "INCONSISTENT"
            report.append({
                "key": key,
                "name": entry.get("name"),
                "owner": entry.get("owner"),
                "replicas": statuses,
                "consistency": consistency,
                "action": action,
            })
            self.logger.log("system", "INTEGRITY_CHECK", key, entry.get("permission"),
                            f"SUCCESS {consistency}")
        return report

    def status(self):
        clients = [
            {
                "client_id": s.get("client_id"),
                "username": s.get("username"),
                "login_time": s.get("login_time"),
                "pid": s.get("pid"),
            }
            for s in self.sessions.active()
        ]
        files = self.metadata.snapshot()["files"]
        servers = []
        for srv in self.storage.servers:
            count = sum(1 for k, e in files.items() if srv.exists(e.get("owner"), k))
            servers.append({
                "name": srv.name,
                "path": srv.path,
                "health": srv.health(),
                "file_count": count,
            })
        distribution = []
        for key in sorted(files):
            entry = files[key]
            locations = [srv.name for srv in self.storage.servers if srv.exists(entry.get("owner"), key)]
            distribution.append({"key": key, "locations": locations})
        return {"clients": clients, "servers": servers, "files": distribution}

    def get_config(self):
        return {
            "storage_servers": len(self.storage.servers),
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def init_system(self):
        ensure_base_dirs()
        if not os.path.isfile(SYSTEM_CONFIG_FILE):
            write_json_atomic(SYSTEM_CONFIG_FILE, default_system_config())
        UserStore()
        return "System initialized."

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/ contents); config/ is preserved."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_base_dirs()
        return "System cleaned up."
