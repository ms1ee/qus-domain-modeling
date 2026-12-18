"""Proxy server: authentication, permissions, locking, caching support and storage coordination."""

import hashlib
import hmac
import os
import re
import shutil
from contextlib import contextmanager

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    TEMP_DIR,
    USERS_CONFIG_FILE,
    client_id_for_process,
    ensure_default_configs,
    ensure_directories,
    load_json,
    load_system_config,
)
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.permissions import PermissionStore, check_access, normalize_level
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager, make_file_id

BUSY_MESSAGE = "File is being written by another process, please retry later."
PERMISSION_HINT = "Invalid permission. Use writable, readonly, or private."
NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


def _format_locations(states):
    return ", ".join(f"{sid}:{states[sid]}" for sid in states)


class Proxy:
    """Central coordinator between clients and storage servers."""

    def __init__(self):
        ensure_default_configs()
        self.system_config = load_system_config()
        ensure_directories(self.system_config["storage_servers"])
        timeout = self.system_config["operation_timeout"]
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.permissions = PermissionStore(timeout=timeout)
        self.sessions = SessionManager(self.system_config["max_clients"], timeout=timeout)
        self.queue = OperationQueue(timeout=timeout)

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.fullmatch(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")

    def _load_users(self):
        data = load_json(USERS_CONFIG_FILE, {})
        users = data.get("users", {}) if isinstance(data, dict) else {}
        return users if isinstance(users, dict) else {}

    def _session_user(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        record = self.sessions.get(session_id)
        if record is None:
            raise FSError("Session expired, please login again.")
        return record["username"]

    def _resolve(self, username, file_name):
        self._validate_name(file_name)
        owner = self.storage.find_owner(file_name, username)
        if owner is None:
            raise FSError("File not found.")
        file_id = make_file_id(owner, file_name)
        level = self.permissions.get_level(file_id)
        return owner, file_id, level

    def _check_permission(self, username, owner, file_id, level, operation):
        allowed = check_access(owner, username, level, operation)
        log_operation(username, "PERMISSION_CHECK", target=file_id, permission=level,
                      verification="GRANTED" if allowed else "DENIED",
                      result=f"operation={operation}")
        if not allowed:
            raise FSError("Permission denied.")

    @contextmanager
    def _write_lock(self, file_id):
        lock = FileLock(os.path.join(TEMP_DIR, f"{file_id}.lock"),
                        timeout=self.system_config["operation_timeout"], wait=0)
        if not lock.try_acquire():
            raise FSError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    # ------------------------------------------------------------- session ops
    def login(self, username, password):
        """Returns (session_id, message). session_id is None on failure."""
        users = self._load_users()
        if username not in users:
            log_operation(username, "LOGIN_FAILED", result="user not found")
            return None, "User does not exist."
        if not hmac.compare_digest(str(users[username]), str(password)):
            log_operation(username, "LOGIN_FAILED", result="incorrect password")
            return None, "Incorrect password."
        session_id, error = self.sessions.login(username, client_id_for_process(), os.getpid())
        if error:
            log_operation(username, "LOGIN_FAILED", result=error)
            return None, error
        log_operation(username, "LOGIN_SUCCESS", result="success")
        return session_id, "Login successful."

    def logout(self, session_id):
        username = self._session_user(session_id)
        self.sessions.logout(session_id)
        log_operation(username, "LOGOUT", result="success")
        return "Logged out successfully."

    # ---------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        username = self._session_user(session_id)
        self._validate_name(file_name)
        level = normalize_level(permission)
        if level is None:
            raise FSError(PERMISSION_HINT)
        file_id = make_file_id(username, file_name)
        if self.storage.exists(username, file_id):
            raise FSError("File already exists.")
        with self._write_lock(file_id):
            entry = self.queue.add(file_id, client_id_for_process(), "CREATE_FILE")
            self.storage.write_replicas(username, file_id, "")
            self.permissions.set_level(file_id, level)
            self.queue.update(file_id, entry, "done")
        log_operation(username, "CREATE_FILE", target=file_id, permission=level,
                      verification="GRANTED", result="success")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        username = self._session_user(session_id)
        owner, file_id, level = self._resolve(username, file_name)
        self._check_permission(username, owner, file_id, level, "read")
        content = self.storage.read_with_recovery(owner, file_id)
        log_operation(username, "READ_FILE", target=file_id, permission=level,
                      verification="GRANTED", result="success")
        return content

    def write_file(self, session_id, file_name, content):
        username = self._session_user(session_id)
        if len(content.encode("utf-8")) > self.system_config["max_file_size"]:
            raise FSError("File exceeds the maximum size of 500KB.")
        owner, file_id, level = self._resolve(username, file_name)
        self._check_permission(username, owner, file_id, level, "write")
        with self._write_lock(file_id):
            entry = self.queue.add(file_id, client_id_for_process(), "WRITE_FILE")
            self.storage.write_replicas(owner, file_id, content)
            self.queue.update(file_id, entry, "done")
        log_operation(username, "WRITE_FILE", target=file_id, permission=level,
                      verification="GRANTED", result="success")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        username = self._session_user(session_id)
        owner, file_id, level = self._resolve(username, file_name)
        self._check_permission(username, owner, file_id, level, "delete")
        with self._write_lock(file_id):
            entry = self.queue.add(file_id, client_id_for_process(), "DELETE_FILE")
            self.storage.delete_replicas(owner, file_id)
            self.permissions.remove(file_id)
            self.queue.update(file_id, entry, "done")
        log_operation(username, "DELETE_FILE", target=file_id, permission=level,
                      verification="GRANTED", result="success")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        username = self._session_user(session_id)
        needle = str(keyword).lower()
        results = []
        for (owner, name), states in sorted(self.storage.all_files().items()):
            if needle not in name.lower():
                continue
            file_id = make_file_id(owner, name)
            level = self.permissions.get_level(file_id)
            if not check_access(owner, username, level, "read"):
                continue
            results.append(f"{owner}/{name} [{level}] replicas: {_format_locations(states)}")
        log_operation(username, "SEARCH_FILE", target=keyword, result=f"{len(results)} match(es)")
        return results

    def list_files(self, session_id, owner=None):
        username = self._session_user(session_id)
        target = owner or username
        lines = []
        for (file_owner, name), states in sorted(self.storage.all_files().items()):
            if file_owner != target:
                continue
            file_id = make_file_id(file_owner, name)
            level = self.permissions.get_level(file_id)
            if not check_access(file_owner, username, level, "read"):
                continue
            lines.append(f"{name} [{level}] replicas: {_format_locations(states)}")
        log_operation(username, "LIST_FILES", target=target, result=f"{len(lines)} file(s)")
        return lines or ["No files found."]

    def integrity_check(self):
        files = self.storage.all_files()
        if not files:
            log_operation("system", "INTEGRITY_CHECK", result="no files")
            return ["No files found."]
        lines = []
        server_ids = self.storage.server_ids
        for (owner, name) in sorted(files):
            states = files[(owner, name)]
            file_id = make_file_id(owner, name)
            digests = {}
            for sid in server_ids:
                if states[sid] != "ok":
                    continue
                text = self.storage.read_replica(owner, file_id, sid)
                if text is None:
                    states[sid] = "missing"
                    continue
                digests[sid] = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if not digests:
                status = "LOST (no readable replica)"
            elif len(set(digests.values())) > 1:
                status = "INCONSISTENT"
            elif len(digests) < len(server_ids):
                status = "DEGRADED (missing replica)"
            else:
                status = "CONSISTENT"
            lines.append(f"{file_id}: {status} | replicas: {_format_locations(states)}")
        log_operation("system", "INTEGRITY_CHECK", result=f"{len(files)} file(s) checked")
        return lines

    # ------------------------------------------------------------ system ops
    def status(self):
        max_clients = self.system_config["max_clients"]
        lines = [f"Active Sessions: {self.sessions.active_count()} / {max_clients}",
                 "Storage Servers:"]
        health = self.storage.health_report()
        for sid in self.storage.server_ids:
            lines.append(f"  {sid}: {'healthy' if health[sid] else 'unavailable'}")
        files = self.storage.all_files()
        lines.append("File Distribution:")
        for sid in self.storage.server_ids:
            count = sum(1 for states in files.values() if states.get(sid) == "ok")
            lines.append(f"  {sid}: {count} replica(s)")
        lines.append(f"Total files: {len(files)}")
        return lines

    def config_summary(self):
        cfg = self.system_config
        return [
            f"Storage servers: {len(cfg['storage_servers'])}",
            f"Maximum clients: {cfg['max_clients']}",
            f"Cache capacity limit: {cfg['cache_size']} files",
            f"Operation timeout: {cfg['operation_timeout']} seconds",
            f"Maximum file size: {cfg['max_file_size']} bytes",
        ]

    def init_system(self):
        ensure_default_configs()
        ensure_directories(self.system_config["storage_servers"])
        log_operation("system", "INIT_SYSTEM", result="success")
        return "System initialized."

    def cleanup_system(self):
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
        ensure_directories(self.system_config["storage_servers"])
        return "System cleaned up. Configuration files were preserved."
