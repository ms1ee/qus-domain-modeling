"""Proxy server: the single entry point for all client operations."""
import hashlib
import os
import shutil

from distributed_fs.concurrency import OperationQueue, ResourceLock
from distributed_fs.config import (
    PERMISSION_LEVELS,
    ensure_config_files,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.naming import display_name, file_id_for, validate_file_name
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_layout
from distributed_fs.permissions import PermissionStore, is_allowed
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageManager

_ACCESS_OPERATIONS = ("read", "write", "delete")


class Proxy:
    def __init__(self):
        ensure_config_files()
        self.system_config = load_system_config()
        ensure_layout(self.system_config["storage_servers"])
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionManager(int(self.system_config["max_clients"]))
        self.permissions = PermissionStore()
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ----- helpers -------------------------------------------------------

    def _current_user(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        session = self.sessions.get_session(session_id)
        if session is None:
            raise FSError("Please login first.")
        return session["username"]

    def _owners(self):
        owners = set(load_users().keys())
        owners.update(owner for owner, _ in self.storage.list_all())
        return sorted(owners)

    def _resolve(self, user, name):
        """Resolve a name to (owner, file_id): own file first, then other users' files."""
        own_id = file_id_for(user, name)
        if self.storage.file_exists(user, own_id):
            return user, own_id
        for owner in self._owners():
            if owner == user:
                continue
            file_id = file_id_for(owner, name)
            if self.storage.file_exists(owner, file_id):
                return owner, file_id
        return None

    def _resolve_or_fail(self, user, name):
        validate_file_name(name)
        resolved = self._resolve(user, name)
        if resolved is None:
            raise FSError("File not found.")
        return resolved

    def _authorize(self, user, operation, owner, file_id):
        level = self.permissions.get(file_id)
        granted = is_allowed(user, owner, level, operation)
        log_permission_check(user, operation, file_id, level, granted)
        if not granted:
            raise FSError("Permission denied.")

    def _logged(self, user, operation, target, action):
        try:
            result = action()
        except FSError as exc:
            log_operation(user, operation, target, "FAILED", f"error={exc}")
            raise
        log_operation(user, operation, target, "SUCCESS")
        return result

    def _lock(self, file_id, exclusive):
        lock = ResourceLock(f"file_{file_id}", exclusive=exclusive,
                            wait_seconds=1.0, stale_after=self.operation_timeout)
        if not lock.acquire():
            raise FSError("File is being written by another process. Please retry later.")
        return lock

    def _mutate(self, user, operation, file_id, action):
        """Run a modifying action under an exclusive lock with queue tracking."""
        lock = self._lock(file_id, exclusive=True)
        queue = OperationQueue(file_id)
        entry_id = None
        status = "failed"
        try:
            entry_id = queue.enqueue(os.getpid(), user, operation)
            result = action()
            status = "done"
            return result
        finally:
            if entry_id is not None:
                queue.complete(entry_id, status)
            lock.release()

    def _ensure_redundancy(self, owner, file_id):
        info = self.storage.inspect(owner, file_id)
        if info["status"] in ("degraded", "inconsistent"):
            recovered = self.storage.recover(owner, file_id)
            if recovered:
                log_operation("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                              f"servers={','.join(recovered)}")
        return info

    @staticmethod
    def _decode(data):
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise FSError("File content is not valid UTF-8 text.")

    # ----- session management ---------------------------------------------

    def login(self, username, password):
        """Authenticate and open a session. Returns (session_id or None, message)."""
        users = load_users()
        if username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "reason=unknown user")
            return None, "User does not exist."
        if users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "reason=wrong password")
            return None, "Incorrect password."
        try:
            session_id = self.sessions.open_session(username, os.getpid())
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", f"reason={exc}")
            return None, str(exc)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id, "Login successful."

    def logout(self, session_id):
        user = self._current_user(session_id)
        self.sessions.close_session(session_id)
        log_operation(user, "LOGOUT", "-", "SUCCESS")

    # ----- file operations ------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        user = self._current_user(session_id)

        def action():
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use full, writable, readonly or private.")
            file_id = file_id_for(user, file_name)

            def create():
                if self.storage.file_exists(user, file_id):
                    raise FSError("File already exists.")
                self.storage.write_bytes(user, file_id, b"")
                self.permissions.set(file_id, permission)

            self._mutate(user, "CREATE_FILE", file_id, create)

        return self._logged(user, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        user = self._current_user(session_id)

        def action():
            owner, file_id = self._resolve_or_fail(user, file_name)
            self._authorize(user, "read", owner, file_id)
            lock = self._lock(file_id, exclusive=False)
            try:
                self._ensure_redundancy(owner, file_id)
                data = self.storage.read_bytes(owner, file_id)
            finally:
                lock.release()
            return self._decode(data)

        return self._logged(user, "READ_FILE", file_name, action)

    def check_access(self, session_id, file_name, operation):
        """Verify permission and return metadata including a content checksum."""
        user = self._current_user(session_id)
        if operation not in _ACCESS_OPERATIONS:
            raise FSError("Invalid operation.")
        owner, file_id = self._resolve_or_fail(user, file_name)
        self._authorize(user, operation, owner, file_id)
        data = self.storage.read_bytes(owner, file_id)
        return {
            "file_id": file_id,
            "owner": owner,
            "checksum": hashlib.sha256(data).hexdigest(),
            "size": len(data),
            "permission": self.permissions.get(file_id),
        }

    def write_file(self, session_id, file_name, content):
        user = self._current_user(session_id)

        def action():
            owner, file_id = self._resolve_or_fail(user, file_name)
            self._authorize(user, "write", owner, file_id)
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise FSError(f"File exceeds the maximum size of {self.max_file_size // 1000}KB.")
            self._mutate(user, "WRITE_FILE", file_id,
                         lambda: self.storage.write_bytes(owner, file_id, data))

        return self._logged(user, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        user = self._current_user(session_id)

        def action():
            owner, file_id = self._resolve_or_fail(user, file_name)
            self._authorize(user, "delete", owner, file_id)

            def remove():
                if not self.storage.file_exists(owner, file_id):
                    raise FSError("File not found.")
                self.storage.delete_replicas(owner, file_id)
                self.permissions.remove(file_id)

            self._mutate(user, "DELETE_FILE", file_id, remove)

        return self._logged(user, "DELETE_FILE", file_name, action)

    def search_files(self, session_id, keyword):
        user = self._current_user(session_id)
        if not keyword:
            raise FSError("Search keyword is required.")
        needle = keyword.lower()
        results = []
        for owner, file_id in self.storage.list_all():
            name = display_name(owner, file_id)
            if needle not in name.lower():
                continue
            level = self.permissions.get(file_id)
            if not is_allowed(user, owner, level, "read"):
                continue
            results.append({
                "name": name,
                "owner": owner,
                "file_id": file_id,
                "permission": level,
                "replicas": self.storage.replica_locations(owner, file_id),
            })
        log_operation(user, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        user = self._current_user(session_id)
        target = owner or user
        entries = []
        for file_owner, file_id in self.storage.list_all():
            if file_owner != target:
                continue
            level = self.permissions.get(file_id)
            if not is_allowed(user, file_owner, level, "read"):
                continue
            entries.append({
                "name": display_name(file_owner, file_id),
                "owner": file_owner,
                "file_id": file_id,
                "permission": level,
                "size": self.storage.file_size(file_owner, file_id),
                "replicas": self.storage.replica_states(file_owner, file_id),
            })
        entries.sort(key=lambda entry: entry["name"])
        log_operation(user, "LIST_FILES", target, "SUCCESS")
        return entries

    # ----- system operations ----------------------------------------------

    def _text_valid(self, owner, file_id):
        try:
            data = self.storage.read_bytes(owner, file_id)
            data.decode("utf-8")
        except (FSError, UnicodeDecodeError):
            return False
        return len(data) <= self.max_file_size

    def integrity_check(self):
        report = []
        for owner, file_id in self.storage.list_all():
            info = self.storage.inspect(owner, file_id)
            action = "none"
            if info["status"] in ("degraded", "inconsistent"):
                recovered = self.storage.recover(owner, file_id)
                if recovered:
                    action = "repaired on " + ", ".join(recovered)
                    log_operation("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                                  f"servers={','.join(recovered)}")
                else:
                    action = "repair failed"
                    log_operation("system", "RECOVER_REPLICA", file_id, "FAILED")
            report.append({
                "name": display_name(owner, file_id),
                "owner": owner,
                "file_id": file_id,
                "status": info["status"],
                "replicas": info["states"],
                "valid_text": self._text_valid(owner, file_id),
                "action": action,
            })
        log_operation("system", "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(report)}")
        return report

    def status(self):
        active = self.sessions.active_sessions()
        servers = {name: ("ONLINE" if ok else "OFFLINE")
                   for name, ok in self.storage.health().items()}
        files = []
        for owner, file_id in self.storage.list_all():
            files.append({
                "name": display_name(owner, file_id),
                "owner": owner,
                "file_id": file_id,
                "replicas": self.storage.replica_locations(owner, file_id),
            })
        return {
            "active_sessions": active,
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "files": files,
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.system_config["storage_servers"]),
            "storage_servers": list(self.system_config["storage_servers"]),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }

    def init_system(self):
        ensure_config_files()
        ensure_layout(self.system_config["storage_servers"])

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            os.makedirs(directory, exist_ok=True)
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_layout(self.system_config["storage_servers"])
