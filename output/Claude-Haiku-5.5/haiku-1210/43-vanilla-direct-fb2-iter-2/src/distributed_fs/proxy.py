"""Proxy server: sessions, authentication, permissions, locking and storage coordination."""
import os

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVER_NAMES,
    clear_directory,
    ensure_directories,
    load_system_config,
    load_users,
)
from distributed_fs.errors import (
    AlreadyExistsError,
    AuthError,
    BusyError,
    InvalidArgumentError,
    NotFoundError,
    PermissionDeniedError,
)
from distributed_fs.locking import FileLock, append_queue_entry
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.permissions import PermissionStore, check_access
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageManager

BUSY_MESSAGE = "File is being written by another process. Please retry later."
INVALID_NAME_CHARS = '/\\:*?"<>|'
MAX_NAME_LENGTH = 128


def validate_file_name(file_name):
    if (
        not file_name
        or len(file_name) > MAX_NAME_LENGTH
        or file_name in (".", "..")
        or file_name != file_name.strip()
        or any(ch in INVALID_NAME_CHARS or ord(ch) < 32 for ch in file_name)
    ):
        raise InvalidArgumentError("Invalid file name.")
    return file_name


class Proxy:
    def __init__(self):
        ensure_directories()
        self.system_config = load_system_config()
        self.storage = StorageManager(SERVER_NAMES)
        self.permissions = PermissionStore()
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionStore(int(self.system_config["max_clients"]), self.operation_timeout)

    # ----- sessions -----------------------------------------------------------
    def connect(self):
        """Register this client process. Raises MaxClientsError when full."""
        session_id = f"client_{os.getpid()}"
        self.sessions.register(session_id, os.getpid())
        return session_id

    def disconnect(self, session_id):
        info = self.sessions.get(session_id)
        if info and info.get("username"):
            log_operation(info["username"], "LOGOUT", "-", "SUCCESS", "disconnect")
        self.sessions.remove(session_id)

    def login(self, session_id, username, password):
        users = load_users()
        if username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "user not found")
            raise AuthError("User not found.")
        if users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid password")
            raise AuthError("Invalid password.")
        self.sessions.set_login(session_id, username)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return username

    def logout(self, session_id):
        username = self.current_user(session_id)
        if username is None:
            raise AuthError("Not logged in.")
        self.sessions.set_logout(session_id)
        log_operation(username, "LOGOUT", "-", "SUCCESS", f"session={session_id}")

    def current_user(self, session_id):
        info = self.sessions.get(session_id)
        return info.get("username") if info else None

    def _require_user(self, session_id):
        user = self.current_user(session_id)
        if not user:
            raise AuthError("Please login first.")
        return user

    # ----- helpers --------------------------------------------------------------
    def _resolve(self, user, file_name):
        """Own file first, otherwise another user's file of the same name."""
        owners = [user] + [o for o in self.storage.list_owners() if o != user]
        for owner in owners:
            identifier = f"{owner}_{file_name}"
            if self.storage.exists(owner, identifier):
                return owner, identifier
        return None

    def _resolve_existing(self, user, file_name, operation):
        found = self._resolve(user, file_name)
        if found is None:
            log_operation(user, operation, file_name, "FAILED", "file not found")
            raise NotFoundError("File not found.")
        return found

    def _authorize(self, user, owner, identifier, operation):
        level = self.permissions.get_level(identifier)
        granted = check_access(user, owner, operation, level)
        log_permission_check(user, operation, identifier, level, granted)
        if not granted:
            raise PermissionDeniedError("Permission denied.")
        return level

    def _acquire_write_lock(self, identifier):
        lock = FileLock(identifier, timeout=self.operation_timeout)
        if not lock.try_acquire():
            raise BusyError(BUSY_MESSAGE)
        return lock

    def _file_info(self, owner, identifier):
        return {
            "identifier": identifier,
            "owner": owner,
            "name": identifier[len(owner) + 1:],
            "permission": self.permissions.get_level(identifier),
            "replicas": self.storage.replicas_present(owner, identifier),
            "size": self.storage.file_size(owner, identifier),
        }

    # ----- file operations ----------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        user = self._require_user(session_id)
        validate_file_name(file_name)
        permission = str(permission).lower()
        if permission not in PERMISSION_LEVELS:
            raise InvalidArgumentError("Invalid permission level. Use full, writable, readonly or private.")
        identifier = f"{user}_{file_name}"
        lock = self._acquire_write_lock(identifier)
        try:
            if self.storage.exists(user, identifier):
                log_operation(user, "CREATE_FILE", file_name, "FAILED", "already exists")
                raise AlreadyExistsError("File already exists.")
            self.storage.write_replicas(user, identifier, "")
            self.permissions.set_level(identifier, permission)
            append_queue_entry(identifier, session_id, "CREATE_FILE")
        finally:
            lock.release()
        log_operation(user, "CREATE_FILE", identifier, "SUCCESS", f"permission={permission}")

    def read_file(self, session_id, file_name):
        user = self._require_user(session_id)
        validate_file_name(file_name)
        owner, identifier = self._resolve_existing(user, file_name, "READ_FILE")
        self._authorize(user, owner, identifier, "read")
        content = self.storage.read_content(owner, identifier)
        log_operation(user, "READ_FILE", identifier, "SUCCESS", f"owner={owner}")
        return content

    def write_file(self, session_id, file_name, content):
        user = self._require_user(session_id)
        validate_file_name(file_name)
        if len(content.encode("utf-8")) > self.max_file_size:
            raise InvalidArgumentError("File size exceeds the 500KB limit.")
        owner, identifier = self._resolve_existing(user, file_name, "WRITE_FILE")
        self._authorize(user, owner, identifier, "write")
        lock = self._acquire_write_lock(identifier)
        try:
            append_queue_entry(identifier, session_id, "WRITE_FILE")
            self.storage.write_replicas(owner, identifier, content)
        finally:
            lock.release()
        log_operation(user, "WRITE_FILE", identifier, "SUCCESS", f"owner={owner} size={len(content)}")

    def delete_file(self, session_id, file_name):
        user = self._require_user(session_id)
        validate_file_name(file_name)
        owner, identifier = self._resolve_existing(user, file_name, "DELETE_FILE")
        self._authorize(user, owner, identifier, "delete")
        lock = self._acquire_write_lock(identifier)
        try:
            append_queue_entry(identifier, session_id, "DELETE_FILE")
            self.storage.delete_replicas(owner, identifier)
            self.permissions.remove(identifier)
        finally:
            lock.release()
        log_operation(user, "DELETE_FILE", identifier, "SUCCESS", f"owner={owner}")

    def search_files(self, session_id, keyword):
        user = self._require_user(session_id)
        results = []
        for owner, identifier in self.storage.list_files():
            info = self._file_info(owner, identifier)
            if keyword.lower() not in info["name"].lower():
                continue
            if not check_access(user, owner, "read", info["permission"]):
                continue
            results.append(info)
        results.sort(key=lambda item: item["identifier"])
        log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        user = self._require_user(session_id)
        target = owner or user
        files = [
            self._file_info(file_owner, identifier)
            for file_owner, identifier in self.storage.list_files()
            if file_owner == target
        ]
        files.sort(key=lambda item: item["name"])
        log_operation(user, "LIST_FILES", target, "SUCCESS", f"files={len(files)}")
        return files

    def check_integrity(self, session_id):
        user = self._require_user(session_id)
        reports = []
        for owner, identifier in self.storage.list_files():
            lock = FileLock(identifier, timeout=self.operation_timeout)
            if not lock.try_acquire():
                reports.append({
                    "identifier": identifier,
                    "owner": owner,
                    "status": "busy",
                    "states": {s: "skipped" for s in SERVER_NAMES},
                })
                continue
            try:
                report = self.storage.repair(owner, identifier)
            finally:
                lock.release()
            report.pop("content", None)
            report.update(identifier=identifier, owner=owner)
            reports.append(report)
        log_operation(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(reports)}")
        return reports

    # ----- system ---------------------------------------------------------------
    def status(self, session_id=None):
        distribution = {}
        for owner, identifier in self.storage.list_files():
            distribution[identifier] = self.storage.replicas_present(owner, identifier)
        return {
            "active_sessions": len(self.sessions.list_sessions()),
            "max_clients": self.sessions.max_clients,
            "sessions": self.sessions.list_sessions(),
            "servers": self.storage.server_status(),
            "distribution": distribution,
        }

    def config_info(self):
        return {
            "storage_servers": len(SERVER_NAMES),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.system_config["operation_timeout"]),
        }

    def init_system(self):
        ensure_directories()

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
        self.storage.clear_all()
        clear_directory(CLIENTS_DIR)
        clear_directory(LOGS_DIR)
        ensure_directories()
