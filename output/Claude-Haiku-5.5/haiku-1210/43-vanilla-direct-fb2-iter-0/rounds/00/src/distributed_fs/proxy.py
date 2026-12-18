"""Proxy server: authentication, permissions, locking and storage coordination."""
import time

from distributed_fs import oplog
from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    ensure_default_configs,
    ensure_directories,
    load_system_config,
    load_users,
    wipe_directory,
)
from distributed_fs.errors import FSError
from distributed_fs.locking import BUSY_MESSAGE, FileLock
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.permissions import PermissionManager
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageManager, identifier

_BAD_NAME_CHARS = ("/", "\\", "\x00")


def validate_file_name(file_name):
    if (
        not file_name
        or file_name in (".", "..")
        or any(ch in file_name for ch in _BAD_NAME_CHARS)
        or len(file_name) > 128
    ):
        raise FSError("Invalid file name.")


class Proxy:
    """Coordinates clients with session, permission and storage services."""

    def __init__(self):
        ensure_directories()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 512000))
        self.storage = StorageManager(self.system_config, self.timeout)
        self.sessions = SessionManager(self.system_config.get("max_clients", 3), self.timeout)
        self.permissions = PermissionManager(self.timeout)

    # ---- session helpers --------------------------------------------------

    def _session(self, session_id):
        if not session_id:
            raise FSError("Not logged in. Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Session is invalid or has expired. Please login again.")
        return session

    def check_access(self, session_id, file_name, operation):
        """Verify permission for an operation. Returns (identifier, metadata)."""
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        key, meta = self.storage.find_file(file_name, user)
        if meta is None:
            raise FSError("File not found.")
        level = self.permissions.get_level(key)
        allowed = PermissionManager.allowed(operation, meta["owner"] == user, level)
        oplog.log_permission_check(user, operation, key, level, allowed)
        if not allowed:
            raise FSError("Permission denied.")
        return key, meta

    def _locked_operation(self, session, operation, key, file_name, action, detail=""):
        """Run a modifying action under the per-file lock with queue tracking."""
        user = session["username"]
        lock = FileLock(f"file_{key}", timeout=self.timeout, wait=0.0)
        if not lock.acquire():
            oplog.log_operation(user, operation, file_name, "BUSY", "file locked by another process")
            raise FSError(BUSY_MESSAGE)
        try:
            queue = OperationQueue(key, self.timeout)
            entry_id = queue.enqueue(session["client_id"], operation)
            try:
                result = action()
            except Exception as exc:
                queue.complete(entry_id, "failed")
                oplog.log_operation(user, operation, file_name, "FAILURE", str(exc))
                raise
            queue.complete(entry_id, "done")
            oplog.log_operation(user, operation, file_name, "SUCCESS", detail)
            return result
        finally:
            lock.release()

    # ---- authentication ---------------------------------------------------

    def login(self, username, password):
        users = load_users()
        if username not in users:
            oplog.log_operation(username, oplog.LOGIN_FAILED, None, "FAILURE", "unknown user")
            raise FSError("Login failed: unknown user.")
        if users[username] != password:
            oplog.log_operation(username, oplog.LOGIN_FAILED, None, "FAILURE", "incorrect password")
            raise FSError("Login failed: incorrect password.")
        try:
            session = self.sessions.create(username)
        except FSError as exc:
            oplog.log_operation(username, oplog.LOGIN_FAILED, None, "FAILURE", str(exc))
            raise
        oplog.log_operation(username, oplog.LOGIN_SUCCESS, None, "SUCCESS", f"client={session['client_id']}")
        return session["session_id"]

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        oplog.log_operation(session["username"], oplog.LOGOUT, None, "SUCCESS")

    # ---- file operations --------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        key = identifier(user, file_name)

        def action():
            if key in self.storage.load_metadata():
                raise FSError("File already exists.")
            written = self.storage.write_replicas(user, file_name, "")
            self.permissions.set_level(key, permission)

            def add(data):
                data[key] = {
                    "owner": user,
                    "file_name": file_name,
                    "created": time.time(),
                    "size": 0,
                    "replicas": written,
                }

            self.storage.mutate_metadata(add)
            return None

        self._locked_operation(session, oplog.CREATE_FILE, key, file_name, action,
                               detail=f"permission={permission}")

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        key, meta = self.check_access(session_id, file_name, "read")
        content, recovered = self.storage.read_content(meta)
        if recovered:
            oplog.log_operation(user, "RECOVER_REPLICA", key, "SUCCESS",
                                f"servers={','.join(recovered)}")
        oplog.log_operation(user, oplog.READ_FILE, key, "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        validate_file_name(file_name)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError(f"File exceeds the {self.max_file_size // 1024}KB size limit.")
        key, meta = self.check_access(session_id, file_name, "write")

        def action():
            written = self.storage.write_replicas(meta["owner"], file_name, content)

            def update(data):
                if key in data:
                    data[key]["size"] = size
                    data[key]["replicas"] = written

            self.storage.mutate_metadata(update)
            return None

        self._locked_operation(session, oplog.WRITE_FILE, key, file_name, action)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        key, meta = self.check_access(session_id, file_name, "delete")
        owner = meta["owner"]

        def action():
            self.storage.remove_replicas(owner, file_name)
            self.permissions.remove(key)

            def drop(data):
                data.pop(key, None)

            self.storage.mutate_metadata(drop)
            return None

        self._locked_operation(session, oplog.DELETE_FILE, key, file_name, action)

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = keyword.lower()
        results = []
        meta_all = self.storage.load_metadata()
        for key in sorted(meta_all):
            meta = meta_all[key]
            if needle not in meta["file_name"].lower():
                continue
            level = self.permissions.get_level(key)
            if not PermissionManager.allowed("read", meta["owner"] == user, level):
                continue
            results.append({
                "identifier": key,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": level,
                "locations": self.storage.locations(meta),
            })
        oplog.log_operation(user, "SEARCH", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner):
        session = self._session(session_id)
        user = session["username"]
        if owner not in load_users():
            raise FSError(f"Unknown user: {owner}.")
        rows = []
        meta_all = self.storage.load_metadata()
        for key in sorted(meta_all):
            meta = meta_all[key]
            if meta["owner"] != owner:
                continue
            level = self.permissions.get_level(key)
            if not PermissionManager.allowed("read", owner == user, level):
                continue
            rows.append({
                "file_name": meta["file_name"],
                "owner": owner,
                "permission": level,
                "size": meta.get("size", 0),
                "replicas": self.storage.replica_presence(meta),
            })
        oplog.log_operation(user, "LIST_FILES", owner, "SUCCESS", f"files={len(rows)}")
        return rows

    # ---- system -----------------------------------------------------------

    def integrity_check(self):
        reports = self.storage.integrity_check()
        oplog.log_operation("system", "INTEGRITY_CHECK", None, "SUCCESS", f"files={len(reports)}")
        return reports

    def status(self):
        return {
            "active_sessions": self.sessions.active(),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.server_status(),
            "files": self.storage.file_distribution(),
        }

    def cleanup(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            wipe_directory(directory)
        ensure_directories()
