"""Proxy server: validates sessions, enforces permissions and coordinates storage."""

import datetime
import os
import shutil

from distributed_fs.errors import FileSystemError
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.metadata import MetadataStore
from distributed_fs.operation_queue import complete_entry, enqueue
from distributed_fs.permissions import check_permission, is_allowed
from distributed_fs.sessions import SessionStore
from distributed_fs.settings import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    STORAGE_SERVERS,
    ensure_environment,
    file_id_for,
    load_system_config,
    load_users,
    validate_file_name,
)
from distributed_fs.storage import StorageManager, checksum

BUSY_MESSAGE = "File is being written by another process. Please retry later."


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


class Proxy:
    """Single entry point used by clients for all operations."""

    def __init__(self):
        ensure_environment()
        self.system_config = load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageManager(STORAGE_SERVERS)
        self.replicas = list(STORAGE_SERVERS[:2])
        self.metadata = MetadataStore(self.timeout)
        self.sessions = SessionStore(self.system_config["max_clients"], self.timeout)

    # ----- session handling -------------------------------------------------

    def login(self, username, password, client_id, pid):
        """Authenticate and create a session. Returns (session_id or None, message)."""
        users = load_users()
        entry = users.get(username)
        if not isinstance(entry, dict):
            log_operation(username, "LOGIN_FAILURE", "-", "user not found")
            return None, "Login failed: user not found."
        if entry.get("password") != password:
            log_operation(username, "LOGIN_FAILURE", "-", "incorrect password")
            return None, "Login failed: incorrect password."
        session_id, error = self.sessions.register(username, client_id, pid)
        if error is not None:
            log_operation(username, "LOGIN_FAILURE", "-", "maximum clients reached")
            return None, error
        log_operation(username, "LOGIN_SUCCESS", "-", "success")
        return session_id, "Login successful."

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            return False
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "success")
        return True

    def _session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FileSystemError("Not logged in. Use: login <username> <password>")
        return session

    # ----- helpers ----------------------------------------------------------

    def _resolve(self, username, file_name):
        """Find the current user's file, or else another user's file with that name."""
        records = self.metadata.all()
        own = records.get(file_id_for(username, file_name))
        if own is not None:
            return own
        for record in records.values():
            if record.get("file_name") == file_name:
                return record
        return None

    def _lock_file(self, file_id):
        lock = FileLock(f"file_{file_id}", self.timeout)
        if not lock.acquire(blocking=False):
            raise FileSystemError(BUSY_MESSAGE)
        return lock

    @staticmethod
    def _require_permission(user, record, operation):
        if not check_permission(user, record["owner"], record["permission"],
                                operation, record["file_name"]):
            raise FileSystemError("Permission denied.")

    # ----- file operations --------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FileSystemError(
                "Invalid permission level. Use one of: full, writable, readonly, private."
            )
        file_id = file_id_for(user, file_name)
        check_permission(user, user, permission, "create", file_name)
        lock = self._lock_file(file_id)
        try:
            if self.metadata.get(file_id) is not None:
                raise FileSystemError("File already exists.")
            entry = enqueue(file_name, session["client_id"], "create")
            self.storage.write_replicas(user, file_name, b"", self.replicas)
            self.metadata.put(file_id, {
                "file_id": file_id,
                "file_name": file_name,
                "owner": user,
                "permission": permission,
                "created": _now(),
                "modified": _now(),
                "size": 0,
                "checksum": checksum(b""),
                "replicas": list(self.replicas),
            })
            complete_entry(file_name, entry)
            log_operation(user, "CREATE_FILE", file_name, "success", level=permission)
        finally:
            lock.release()

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        record = self._resolve(user, file_name)
        if record is None:
            raise FileSystemError("File not found.")
        self._require_permission(user, record, "read")
        data, repaired = self.storage.read_intact(record)
        if repaired:
            log_operation("system", "RECOVER_REPLICA", record["file_id"],
                          f"recovered {', '.join(repaired)}")
        log_operation(user, "READ_FILE", record["file_name"], "success")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        record = self._resolve(user, file_name)
        if record is None:
            raise FileSystemError("File not found.")
        self._require_permission(user, record, "write")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FileSystemError("File exceeds the 500KB size limit.")
        lock = self._lock_file(record["file_id"])
        try:
            entry = enqueue(record["file_name"], session["client_id"], "write")
            self.storage.write_replicas(record["owner"], record["file_name"],
                                        data, record["replicas"])
            self.metadata.update(record["file_id"], {
                "size": len(data),
                "checksum": checksum(data),
                "modified": _now(),
            })
            complete_entry(record["file_name"], entry)
            log_operation(user, "WRITE_FILE", record["file_name"], "success")
        finally:
            lock.release()

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        record = self._resolve(user, file_name)
        if record is None:
            raise FileSystemError("File not found.")
        self._require_permission(user, record, "delete")
        lock = self._lock_file(record["file_id"])
        try:
            entry = enqueue(record["file_name"], session["client_id"], "delete")
            self.storage.delete_replicas(record)
            self.metadata.remove(record["file_id"])
            complete_entry(record["file_name"], entry)
            log_operation(user, "DELETE_FILE", record["file_name"], "success")
        finally:
            lock.release()

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        rows = []
        records = sorted(self.metadata.all().values(), key=lambda r: r["file_name"])
        for record in records:
            if record["owner"] != target:
                continue
            if not is_allowed(user, record["owner"], record["permission"], "read"):
                continue
            rows.append({
                "file_name": record["file_name"],
                "owner": record["owner"],
                "permission": record["permission"],
                "size": record.get("size", 0),
                "replicas": {s: self.storage.replica_exists(record, s)
                             for s in record["replicas"]},
            })
        return rows

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        keyword_l = keyword.lower()
        locations = {}
        for server, file_id in self.storage.scan_replicas():
            locations.setdefault(file_id, []).append(server)
        results = []
        for file_id in sorted(locations):
            record = self.metadata.get(file_id)
            if record is None:
                continue
            if keyword_l not in record["file_name"].lower():
                continue
            if not is_allowed(user, record["owner"], record["permission"], "read"):
                continue
            results.append({
                "file_name": record["file_name"],
                "owner": record["owner"],
                "locations": sorted(locations[file_id]),
            })
        return results

    # ----- system operations ------------------------------------------------

    def integrity_check(self):
        results = []
        for file_id, record in sorted(self.metadata.all().items()):
            info = self.storage.integrity(record)
            if info["repaired"]:
                log_operation("system", "RECOVER_REPLICA", file_id,
                              f"repaired {', '.join(info['repaired'])}")
            results.append({
                "file_id": file_id,
                "file_name": record["file_name"],
                "owner": record["owner"],
                **info,
            })
        return results

    def system_status(self):
        distribution = {server: 0 for server in self.storage.server_names}
        for server, _file_id in self.storage.scan_replicas():
            if server in distribution:
                distribution[server] += 1
        files = []
        for record in sorted(self.metadata.all().values(), key=lambda r: r["file_name"]):
            files.append({
                "file_name": record["file_name"],
                "owner": record["owner"],
                "replicas": [s for s in record["replicas"]
                             if self.storage.replica_exists(record, s)],
            })
        return {
            "active_sessions": self.sessions.active(),
            "max_clients": int(self.system_config["max_clients"]),
            "servers": self.storage.health_report(),
            "distribution": distribution,
            "files": files,
        }

    def config_summary(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "storage_servers": list(self.storage.server_names),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.timeout,
        }

    def cleanup_system(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_environment()
