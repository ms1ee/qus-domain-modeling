"""Proxy server: authentication, access control, replication and file operations."""

import os
import shutil
import uuid

from distributed_fs.config import ensure_default_config, load_system_config, load_users
from distributed_fs.errors import (
    AuthenticationFailed,
    DFSError,
    FileBusy,
    FileExists,
    FileNotFound,
    InvalidInput,
    NotLoggedIn,
)
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.metadata import (
    create_entry,
    find_file,
    get_entry,
    get_index,
    now_iso,
    remove_entry,
    update_entry,
)
from distributed_fs.operation_queue import complete_operation, enqueue_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    ensure_base_dirs,
)
from distributed_fs.permissions import (
    check_access,
    get_level,
    remove_level,
    set_level,
    verify_access,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager, sha256_hex

BUSY_MESSAGE = "File is being written by another process. Please retry later."


def validate_file_name(file_name):
    invalid = (
        not file_name
        or file_name in (".", "..")
        or any(ch in file_name for ch in '/\\:*?"<>|')
        or any(ch.isspace() for ch in file_name)
    )
    if invalid:
        raise InvalidInput("Invalid file name.")


class Proxy:
    """Entry point for all file operations.

    Errors are raised as DFSError subclasses (which are also the matching
    built-in exception types, e.g. PermissionError / FileNotFoundError).
    """

    def __init__(self):
        ensure_default_config()
        self.system_config = load_system_config()
        self.storage = StorageManager(self.system_config.get("storage_servers"))
        self.sessions = SessionManager(self.system_config)
        self.operation_timeout = int(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))

    # ----- session helpers -------------------------------------------------

    def _require_session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise NotLoggedIn("Not logged in. Please login first.")
        return session

    def _optional_user(self, session_id):
        session = self.sessions.get(session_id)
        return session["username"] if session else None

    def _locate(self, user, file_name):
        validate_file_name(file_name)
        file_id = find_file(user, file_name)
        entry = get_entry(file_id) if file_id else None
        if entry is None:
            raise FileNotFound("File not found.")
        return file_id, entry

    def _acquire_write_lock(self, file_id):
        lock = FileLock(f"write_{file_id}", stale_after=self.operation_timeout)
        if not lock.acquire(timeout=0):
            raise FileBusy(BUSY_MESSAGE)
        return lock

    # ----- authentication --------------------------------------------------

    def login(self, username, password, client_id=None):
        """Authenticate a user and return a new session id."""
        users = load_users()
        record = users.get(username)
        if record is None:
            log_operation(username, "LOGIN_FAILURE", None, None, "FAILURE",
                          "unknown username")
            raise AuthenticationFailed("Login failed: unknown username.")
        stored = record.get("password") if isinstance(record, dict) else record
        if stored != password:
            log_operation(username, "LOGIN_FAILURE", None, None, "FAILURE",
                          "incorrect password")
            raise AuthenticationFailed("Login failed: incorrect password.")
        session_id = self.sessions.create(
            client_id or f"proxy_{uuid.uuid4().hex[:8]}", username)
        log_operation(username, "LOGIN_SUCCESS", None, None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", None, None, "SUCCESS")

    # ----- file operations -------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        permission = (permission or "").lower()
        if permission not in PERMISSION_LEVELS:
            raise InvalidInput("Invalid permission. Use full, writable, readonly or private.")
        file_id = f"{user}_{file_name}"
        stamp = now_iso()
        entry = {
            "owner": user,
            "file_name": file_name,
            "created": stamp,
            "modified": stamp,
            "size": 0,
            "checksum": sha256_hex(b""),
        }
        if not create_entry(file_id, entry):
            raise FileExists("File already exists.")
        try:
            self.storage.write_replicas(user, file_id, b"")
        except DFSError:
            remove_entry(file_id)
            raise
        set_level(file_id, permission)
        log_operation(user, "CREATE_FILE", file_id, permission, "SUCCESS")

    def read_file(self, session_id, file_name):
        """Return the content of a file as a string."""
        session = self._require_session(session_id)
        user = session["username"]
        file_id, entry = self._locate(user, file_name)
        verify_access(user, entry["owner"], file_id, "read")
        data = self.storage.read_verified(entry["owner"], file_id, entry["checksum"])
        log_operation(user, "READ_FILE", file_id, get_level(file_id), "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        client_id = session.get("client_id", "-")
        file_id, entry = self._locate(user, file_name)
        owner = entry["owner"]
        verify_access(user, owner, file_id, "write")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise InvalidInput("File exceeds the 500KB size limit.")
        lock = self._acquire_write_lock(file_id)
        try:
            op_id = enqueue_operation(file_id, client_id, "WRITE_FILE")
            try:
                self.storage.write_replicas(owner, file_id, data)
                update_entry(file_id, size=len(data), checksum=sha256_hex(data),
                             modified=now_iso())
                complete_operation(file_id, op_id, "done")
            except Exception:
                complete_operation(file_id, op_id, "failed")
                raise
        finally:
            lock.release()
        log_operation(user, "WRITE_FILE", file_id, get_level(file_id), "SUCCESS")

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        client_id = session.get("client_id", "-")
        file_id, entry = self._locate(user, file_name)
        owner = entry["owner"]
        verify_access(user, owner, file_id, "delete")
        level = get_level(file_id)
        lock = self._acquire_write_lock(file_id)
        try:
            op_id = enqueue_operation(file_id, client_id, "DELETE_FILE")
            try:
                self.storage.delete_replicas(owner, file_id)
                remove_entry(file_id)
                remove_level(file_id)
                complete_operation(file_id, op_id, "done")
            except Exception:
                complete_operation(file_id, op_id, "failed")
                raise
        finally:
            lock.release()
        log_operation(user, "DELETE_FILE", file_id, level, "SUCCESS")

    def search_files(self, session_id, keyword):
        """Search file names across all storage servers the user may read."""
        user = self._require_session(session_id)["username"]
        needle = (keyword or "").lower()
        index = get_index()
        results = []
        for file_id in sorted(index):
            entry = index[file_id]
            if needle not in entry.get("file_name", "").lower():
                continue
            owner = entry.get("owner")
            if not check_access(user, owner, file_id, "read"):
                continue
            results.append({
                "file_id": file_id,
                "file_name": entry.get("file_name"),
                "owner": owner,
                "permission": get_level(file_id),
                "locations": self.storage.locations(owner, file_id),
            })
        log_operation(user, "SEARCH_FILE", keyword, None, "SUCCESS",
                      f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        """List the files of ``owner`` (default: current user) and their distribution."""
        user = self._require_session(session_id)["username"]
        owner = owner or user
        index = get_index()
        results = []
        for file_id in sorted(index):
            entry = index[file_id]
            if entry.get("owner") != owner:
                continue
            if not check_access(user, owner, file_id, "read"):
                continue
            results.append({
                "file_id": file_id,
                "file_name": entry.get("file_name"),
                "owner": owner,
                "permission": get_level(file_id),
                "size": entry.get("size", 0),
                "replicas": self.storage.replica_states(owner, file_id),
            })
        log_operation(user, "LIST_FILES", owner, None, "SUCCESS")
        return results

    # ----- system operations -----------------------------------------------

    def integrity_check(self, session_id=None):
        """Verify all files, recovering damaged replicas where possible."""
        user = self._optional_user(session_id)
        index = get_index()
        results = [self.storage.check_integrity(file_id, index[file_id])
                   for file_id in sorted(index)]
        log_operation(user, "INTEGRITY_CHECK", None, None, "SUCCESS",
                      f"files={len(results)}")
        return results

    def status(self, session_id=None):
        """Return active sessions, storage server health and file distribution."""
        active = self.sessions.active_sessions()
        index = get_index()
        distribution = {sid: 0 for sid in self.storage.server_ids}
        files = {}
        for file_id in sorted(index):
            entry = index[file_id]
            locations = self.storage.locations(entry.get("owner"), file_id)
            files[file_id] = locations
            for sid in locations:
                distribution[sid] = distribution.get(sid, 0) + 1
        return {
            "active_sessions": len(active),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.health_status(),
            "distribution": distribution,
            "files": files,
        }

    def show_config(self):
        return {
            "storage_server_count": len(self.storage.server_ids),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config.get("cache_size", 5)),
            "operation_timeout": self.operation_timeout,
        }

    def init_system(self):
        ensure_default_config()

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) but keep config/."""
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
        ensure_base_dirs()
