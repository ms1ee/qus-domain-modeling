"""Proxy server: authentication, sessions, permissions and coordination of storage servers."""

import os
import re
import shutil
import time
from collections import Counter

from distributed_fs.errors import (
    AuthError,
    BusyError,
    FSError,
    NotFoundError,
    PermissionDeniedError,
    SessionError,
    ValidationError,
)
from distributed_fs.filelock import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    TEMP_DIR,
    USERS_FILE,
    ensure_default_configs,
    ensure_directories,
    load_system_config,
    read_json,
    write_json,
)
from distributed_fs.permissions import (
    OP_DELETE,
    OP_READ,
    OP_WRITE,
    get_permission,
    is_granted,
    load_permissions,
    remove_permission,
    require_permission,
    set_permission,
)
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster

BUSY_MESSAGE = "File is being written by another process, please retry later."
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class Proxy:
    """Single entry point used by clients for all file operations."""

    def __init__(self):
        ensure_directories()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(
            self.system_config["storage_servers"],
            int(self.system_config["replicas"]),
        )
        self.sessions = SessionManager(self.max_clients)

    # ----- helpers ------------------------------------------------------------
    def _lock(self, name):
        return FileLock(name, timeout=self.operation_timeout)

    def _session(self, session_id):
        if not session_id:
            raise SessionError("Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise SessionError("Session expired or invalid. Please login again.")
        return session

    @staticmethod
    def _validate_name(file_name):
        if not NAME_PATTERN.match(file_name or ""):
            raise ValidationError(
                "Invalid file name. Use letters, digits, '.', '-', '_' (max 128 characters)."
            )

    @staticmethod
    def _resolve(username, file_name, index):
        """Find the file: the user's own file first, otherwise another user's file."""
        own_id = f"{username}_{file_name}"
        if own_id in index:
            return own_id, index[own_id]
        matches = sorted(
            file_id
            for file_id, entry in index.items()
            if entry.get("file_name") == file_name and entry.get("owner") != username
        )
        if matches:
            return matches[0], index[matches[0]]
        raise NotFoundError("File not found.")

    def _record_queue(self, file_id, client_id, operation, result):
        """Append an entry to temp/queue_<file_id>.json (kept after completion)."""
        path = os.path.join(TEMP_DIR, f"queue_{file_id}.json")
        with FileLock(f"queue_{file_id}", timeout=self.operation_timeout):
            entries = read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            entries.append(
                {
                    "client_id": client_id,
                    "timestamp": time.time(),
                    "operation": operation,
                    "result": result,
                }
            )
            write_json(path, entries)

    def _replica_status(self, owner, file_id):
        status = {}
        for server in self.storage.servers:
            if not self.storage.is_healthy(server):
                status[server] = "unavailable"
            elif self.storage.has_copy(server, owner, file_id):
                status[server] = "ok"
            else:
                status[server] = "missing"
        return status

    # ----- authentication -----------------------------------------------------
    def login(self, username, password):
        users = read_json(USERS_FILE, {})
        if not isinstance(users, dict) or username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "unknown user")
            raise AuthError("User not found.")
        if users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "wrong password")
            raise AuthError("Incorrect password.")
        client_id = f"client_{os.getpid()}"
        try:
            session_id = self.sessions.login(username, client_id)
        except SessionError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        session = self.sessions.logout(session_id)
        if session is not None:
            log_operation(session["username"], "LOGOUT", "-", "SUCCESS")
        return session is not None

    # ----- file operations ----------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise ValidationError(
                "Invalid permission. Use one of: full, writable, readonly, private."
            )
        file_id = f"{username}_{file_name}"
        lock = self._lock(file_id)
        if not lock.try_acquire():
            raise BusyError(BUSY_MESSAGE)
        try:
            if file_id in self.storage.load_index():
                raise ValidationError("File already exists.")
            stored = self.storage.write_all(username, file_id, b"")
            if not stored:
                raise FSError("No storage server is available.")

            def add(index):
                index[file_id] = {
                    "owner": username,
                    "file_name": file_name,
                    "size": 0,
                    "created": time.time(),
                    "replicas": stored,
                }

            self.storage.update_index(add)
            set_permission(file_id, permission)
        except FSError as exc:
            log_operation(username, "CREATE_FILE", file_id, "FAILED", str(exc))
            raise
        finally:
            lock.release()
        log_operation(username, "CREATE_FILE", file_id, "SUCCESS", f"permission={permission}")
        self._record_queue(file_id, session["client_id"], "CREATE_FILE", "SUCCESS")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        index = self.storage.load_index()
        file_id, entry = self._resolve(username, file_name, index)
        owner = entry["owner"]
        try:
            require_permission(username, file_id, owner, get_permission(file_id), OP_READ)
            result = self.storage.read_consistent(owner, file_id)
            if result is None:
                raise FSError("File data is unavailable on all storage servers.")
            data, to_repair = result
            if to_repair:
                repaired = self.storage.heal(owner, file_id, to_repair, data)
                if repaired:
                    log_operation(
                        username, "RECOVER", file_id, "SUCCESS",
                        f"recovered replicas={','.join(repaired)}",
                    )
        except FSError as exc:
            log_operation(username, "READ_FILE", file_id, "FAILED", str(exc))
            raise
        log_operation(username, "READ_FILE", file_id, "SUCCESS")
        self._record_queue(file_id, session["client_id"], "READ_FILE", "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise ValidationError("File exceeds the 500KB size limit.")
        index = self.storage.load_index()
        file_id, entry = self._resolve(username, file_name, index)
        owner = entry["owner"]
        try:
            require_permission(username, file_id, owner, get_permission(file_id), OP_WRITE)
        except FSError as exc:
            log_operation(username, "WRITE_FILE", file_id, "FAILED", str(exc))
            raise
        lock = self._lock(file_id)
        if not lock.try_acquire():
            log_operation(username, "WRITE_FILE", file_id, "BUSY", "locked by another process")
            raise BusyError(BUSY_MESSAGE)
        try:
            stored = self.storage.write_all(owner, file_id, data)
            if not stored:
                raise FSError("No storage server is available.")

            def update(idx):
                if file_id in idx:
                    idx[file_id]["size"] = len(data)
                    idx[file_id]["replicas"] = stored
                    idx[file_id]["modified"] = time.time()

            self.storage.update_index(update)
        except FSError as exc:
            log_operation(username, "WRITE_FILE", file_id, "FAILED", str(exc))
            raise
        finally:
            lock.release()
        log_operation(username, "WRITE_FILE", file_id, "SUCCESS", f"size={len(data)}")
        self._record_queue(file_id, session["client_id"], "WRITE_FILE", "SUCCESS")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        index = self.storage.load_index()
        file_id, entry = self._resolve(username, file_name, index)
        owner = entry["owner"]
        try:
            require_permission(username, file_id, owner, get_permission(file_id), OP_DELETE)
        except FSError as exc:
            log_operation(username, "DELETE_FILE", file_id, "FAILED", str(exc))
            raise
        lock = self._lock(file_id)
        if not lock.try_acquire():
            log_operation(username, "DELETE_FILE", file_id, "BUSY", "locked by another process")
            raise BusyError(BUSY_MESSAGE)
        try:
            self.storage.remove_all(owner, file_id)

            def drop(idx):
                idx.pop(file_id, None)

            self.storage.update_index(drop)
            remove_permission(file_id)
        finally:
            lock.release()
        log_operation(username, "DELETE_FILE", file_id, "SUCCESS")
        self._record_queue(file_id, session["client_id"], "DELETE_FILE", "SUCCESS")
        return "File deleted successfully."

    def search_files(self, keyword):
        """Return (server, owner, file_id) for matching replicas on all storage servers."""
        return self.storage.find_copies(keyword)

    def list_files(self, session_id):
        username = self._session(session_id)["username"]
        index = self.storage.load_index()
        permissions = load_permissions()
        result = []
        for file_id in sorted(index):
            entry = index[file_id]
            owner = entry["owner"]
            level = permissions.get(file_id, "private")
            if not is_granted(username, owner, level, OP_READ):
                continue
            result.append(
                {
                    "file_id": file_id,
                    "owner": owner,
                    "file_name": entry.get("file_name", file_id),
                    "permission": level,
                    "size": entry.get("size", 0),
                    "replicas": self._replica_status(owner, file_id),
                }
            )
        return result

    # ----- integrity and status -----------------------------------------------
    def integrity_check(self):
        index = self.storage.load_index()
        report = []
        for file_id in sorted(index):
            entry = index[file_id]
            owner = entry["owner"]
            statuses = {}
            copies = {}
            for server in self.storage.servers:
                if not self.storage.is_healthy(server):
                    statuses[server] = "unavailable"
                    continue
                data = self.storage.read_copy(server, owner, file_id)
                if data is None:
                    statuses[server] = "missing"
                else:
                    copies[server] = data
                    statuses[server] = "ok"
            if not copies:
                report.append({"file_id": file_id, "status": "LOST", "replicas": statuses})
                continue
            good = Counter(copies.values()).most_common(1)[0][0]
            to_fix = []
            for server in self.storage.servers:
                if server in copies and copies[server] != good:
                    statuses[server] = "corrupted"
                    to_fix.append(server)
                elif statuses[server] == "missing":
                    to_fix.append(server)
            if to_fix:
                repaired = self.storage.heal(owner, file_id, to_fix, good) or []
                for server in repaired:
                    statuses[server] = "recovered"
            values = set(statuses.values())
            if values == {"ok"}:
                overall = "CONSISTENT"
            elif values <= {"ok", "recovered"}:
                overall = "REPAIRED"
            else:
                overall = "DEGRADED"
            log_operation(owner, "INTEGRITY_CHECK", file_id, overall)
            report.append({"file_id": file_id, "status": overall, "replicas": statuses})
        return report

    def status(self):
        index = self.storage.load_index()
        files = []
        for file_id in sorted(index):
            entry = index[file_id]
            present = [
                server
                for server in self.storage.servers
                if self.storage.has_copy(server, entry["owner"], file_id)
            ]
            files.append({"file_id": file_id, "owner": entry["owner"], "replicas": present})
        return {
            "active_sessions": self.sessions.active_sessions(),
            "max_clients": self.max_clients,
            "servers": {server: self.storage.is_healthy(server) for server in self.storage.servers},
            "files": files,
        }

    # ----- system management --------------------------------------------------
    def init_system(self):
        ensure_directories()
        ensure_default_configs()
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_directories()
        return "System cleaned up."
