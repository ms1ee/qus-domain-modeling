"""Proxy server: sessions, permissions, locking, queueing and storage access."""

import contextlib
import os
import shutil

from distributed_fs import config, logger, paths, permissions
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.opqueue import OperationQueue
from distributed_fs.session import SessionStore
from distributed_fs.storage import StorageManager


class Proxy:
    def __init__(self):
        config.ensure_layout()
        self.system_config = config.load_system_config()
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionStore(self.max_clients)
        self.queue = OperationQueue()

    # ----- helpers -----------------------------------------------------------
    def _session(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise FSError("Please login first.")
        return info

    @staticmethod
    def _validate_name(name):
        if not name or name in (".", "..") or "/" in name or "\\" in name:
            raise FSError("Invalid file name.")

    def _resolve_owner(self, username, name):
        """Current user's file first, otherwise another user's file of that name."""
        if self.storage.exists(username, name):
            return username
        for other in sorted(config.load_users()):
            if other != username and self.storage.exists(other, name):
                return other
        return None

    def _require_file(self, username, name):
        owner = self._resolve_owner(username, name)
        if owner is None:
            raise FSError("File not found.")
        return owner

    @contextlib.contextmanager
    def _file_lock(self, key):
        lock = FileLock(os.path.join(paths.TEMP_DIR, f"{key}.lock"), self.operation_timeout)
        if not lock.acquire():
            raise FSError(
                f"File '{key}' is being written by another process. Please retry later."
            )
        try:
            yield lock
        finally:
            lock.release()

    # ----- sessions ----------------------------------------------------------
    def login(self, username, password, client_id):
        users = config.load_users()
        info = users.get(username)
        if info is None or info.get("password") != password:
            logger.log(username, "LOGIN_FAILED", None, "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.register(username, client_id)
        except FSError as exc:
            logger.log(username, "LOGIN_REJECTED", None, "FAILED", str(exc))
            raise
        logger.log(username, "LOGIN_SUCCESS", None, "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            return
        self.sessions.remove(session_id)
        logger.log(info["username"], "LOGOUT", None, "SUCCESS", f"client={info['client_id']}")

    # ----- file operations ---------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        info = self._session(session_id)
        username = info["username"]
        self._validate_name(file_name)
        key = permissions.file_key(username, file_name)
        if permission not in permissions.LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        try:
            with self._file_lock(key):
                if self.storage.exists(username, file_name):
                    raise FSError("File already exists.")
                self.storage.write(username, file_name, "")
                permissions.set_level(key, permission)
        except FSError as exc:
            logger.log(username, "CREATE_FILE", key, "FAILED", str(exc))
            raise
        logger.log(username, "CREATE_FILE", key, "SUCCESS", f"permission={permission}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        info = self._session(session_id)
        username = info["username"]
        self._validate_name(file_name)
        owner = self._require_file(username, file_name)
        key = permissions.file_key(owner, file_name)
        permissions.verify(username, owner, file_name, "read")
        try:
            content = self.storage.read(owner, file_name)
        except FSError as exc:
            logger.log(username, "READ_FILE", key, "FAILED", str(exc))
            raise
        logger.log(username, "READ_FILE", key, "SUCCESS", f"size={len(content)}")
        return content

    def write_file(self, session_id, file_name, content):
        info = self._session(session_id)
        username = info["username"]
        client_id = info["client_id"]
        self._validate_name(file_name)
        if len(content.encode("utf-8")) > self.max_file_size:
            raise FSError("Content exceeds the maximum file size of 500KB.")
        owner = self._require_file(username, file_name)
        key = permissions.file_key(owner, file_name)
        permissions.verify(username, owner, file_name, "write")
        try:
            with self._file_lock(key):
                entry_id = self.queue.record(key, client_id, username, "WRITE_FILE")
                status = "FAILED"
                try:
                    self.storage.write(owner, file_name, content)
                    status = "COMPLETED"
                finally:
                    self.queue.complete(key, entry_id, status)
        except FSError as exc:
            logger.log(username, "WRITE_FILE", key, "FAILED", str(exc))
            raise
        logger.log(username, "WRITE_FILE", key, "SUCCESS", f"size={len(content)}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        info = self._session(session_id)
        username = info["username"]
        self._validate_name(file_name)
        owner = self._require_file(username, file_name)
        key = permissions.file_key(owner, file_name)
        permissions.verify(username, owner, file_name, "delete")
        try:
            with self._file_lock(key):
                self.storage.delete(owner, file_name)
                permissions.remove_level(key)
        except FSError as exc:
            logger.log(username, "DELETE_FILE", key, "FAILED", str(exc))
            raise
        logger.log(username, "DELETE_FILE", key, "SUCCESS")
        return "File deleted successfully."

    def search(self, session_id, keyword):
        info = self._session(session_id)
        username = info["username"]
        levels = config.load_permissions()
        results = []
        for (owner, name), servers in sorted(self.storage.list_files().items()):
            if keyword.lower() not in name.lower():
                continue
            key = permissions.file_key(owner, name)
            level = levels.get(key, permissions.DEFAULT_LEVEL)
            results.append(
                {
                    "owner": owner,
                    "name": name,
                    "permission": level,
                    "servers": servers,
                    "accessible": permissions.is_granted(username, owner, level, "read"),
                }
            )
        logger.log(username, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        info = self._session(session_id)
        username = info["username"]
        target = owner or username
        if target not in config.load_users():
            raise FSError(f"Unknown user: {target}")
        levels = config.load_permissions()
        files = []
        for (file_owner, name), servers in sorted(self.storage.list_files().items()):
            if file_owner != target:
                continue
            key = permissions.file_key(file_owner, name)
            level = levels.get(key, permissions.DEFAULT_LEVEL)
            if target != username and not permissions.is_granted(
                username, file_owner, level, "read"
            ):
                continue
            files.append(
                {
                    "name": name,
                    "owner": file_owner,
                    "key": key,
                    "permission": level,
                    "replicas": servers,
                }
            )
        logger.log(username, "LIST_FILES", target, "SUCCESS", f"count={len(files)}")
        return files

    def integrity_check(self, session_id):
        info = self._session(session_id)
        username = info["username"]
        results = []
        for owner, name in sorted(self.storage.list_files()):
            results.append(self.storage.integrity(owner, name))
        logger.log(username, "INTEGRITY_CHECK", None, "SUCCESS", f"files={len(results)}")
        return results

    # ----- system ------------------------------------------------------------
    def status(self):
        active = self.sessions.active()
        files = self.storage.list_files()
        distribution = {server: 0 for server in self.storage.server_names}
        for servers in files.values():
            for server in servers:
                distribution[server] = distribution.get(server, 0) + 1
        return {
            "active_sessions": len(active),
            "max_clients": self.max_clients,
            "servers": self.storage.health_report(),
            "total_files": len(files),
            "distribution": distribution,
        }

    def get_config(self):
        return {
            "storage_servers": len(self.system_config["storage_servers"]),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }

    def init_system(self):
        config.ensure_layout()
        logger.log(None, "INIT_SYSTEM", None, "SUCCESS")
        return "System initialized."

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) and keep config/."""
        for root in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(root):
                continue
            for entry in os.listdir(root):
                path = os.path.join(root, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        config.ensure_layout()
        return "System cleaned up."
