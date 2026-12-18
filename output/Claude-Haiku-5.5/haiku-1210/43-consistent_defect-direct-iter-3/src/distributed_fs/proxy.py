"""Proxy server: authentication, permission checks, concurrency control and
coordination of the storage servers."""

import os
import shutil
import uuid

from distributed_fs import config
from distributed_fs import logger
from distributed_fs import opqueue
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.permissions import PermissionStore, is_allowed, normalize_level
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageManager, make_file_id

BUSY_MESSAGE = "File is being written by another process. Please retry later."
NOT_LOGGED_IN = "Not logged in. Please login first."
_INVALID_CHARS = set('/\\:*?"<>|')


def validate_file_name(name):
    if (not name or len(name) > 128 or name in (".", "..")
            or name.startswith(".") or name.endswith(".tmp")):
        raise FSError("Invalid file name.")
    for ch in name:
        if ch in _INVALID_CHARS or ord(ch) < 32 or ch.isspace():
            raise FSError("Invalid file name.")


class Proxy:
    def __init__(self):
        config.ensure_directories()
        self.system_config = config.load_system_config()
        self.client_id = f"client_{os.getpid()}"
        self.storage = StorageManager(self.system_config["servers"])
        self.sessions = SessionStore(int(self.system_config["max_clients"]))
        self.permissions = PermissionStore()
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ----- session helpers ---------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise FSError(NOT_LOGGED_IN)
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError(NOT_LOGGED_IN)
        return session

    def _check_access(self, username, owner, file_id, operation):
        level = self.permissions.get_level(file_id)
        allowed = is_allowed(level, operation, owner == username)
        logger.log_operation(
            username, "PERMISSION_CHECK", file_id, "ALLOWED" if allowed else "DENIED",
            f"operation={operation} permission={level}",
        )
        if not allowed:
            raise FSError("Permission denied.")
        return level

    def authorize(self, session_id, file_name, operation):
        """Resolve the file for the current user and verify permission.

        Returns the owner of the file.
        """
        username = self._session(session_id)["username"]
        validate_file_name(file_name)
        owner = self.storage.resolve_owner(file_name, username)
        if owner is None:
            raise FSError("File not found.")
        self._check_access(username, owner, make_file_id(owner, file_name), operation)
        return owner

    def _readable(self, username, owner, file_id):
        level = self.permissions.get_level(file_id)
        return is_allowed(level, "read", owner == username)

    def _locked_operation(self, file_id, operation, username, func):
        lock = FileLock(os.path.join(config.TEMP_DIR, f"{file_id}.lock"),
                        timeout=self.operation_timeout)
        if not lock.try_acquire():
            raise FSError(BUSY_MESSAGE)
        record = opqueue.enqueue(file_id, self.client_id, operation, username)
        status = "failed"
        try:
            result = func()
            status = "completed"
            return result
        finally:
            opqueue.complete(record, status)
            lock.release()

    # ----- authentication ----------------------------------------------
    def login(self, username, password):
        users = config.load_users()
        if username not in users:
            logger.log_operation(username, "LOGIN_FAILED", "-", "failed", "reason=user_not_found")
            raise FSError("User not found.")
        if users[username] != password:
            logger.log_operation(username, "LOGIN_FAILED", "-", "failed", "reason=wrong_password")
            raise FSError("Incorrect password.")
        session_id = uuid.uuid4().hex
        session = {
            "session_id": session_id,
            "client_id": self.client_id,
            "username": username,
            "status": "online",
            "pid": os.getpid(),
            "login_time": config_time(),
        }
        if not self.sessions.add(session):
            logger.log_operation(username, "LOGIN_FAILED", "-", "failed", "reason=max_clients")
            raise FSError("Maximum number of clients reached.")
        logger.log_operation(username, "LOGIN_SUCCESS", "-", "success",
                             f"client={self.client_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        logger.log_operation(session["username"], "LOGOUT", "-", "success")
        return session["username"]

    def active_sessions(self):
        return self.sessions.list_active()

    # ----- file operations ---------------------------------------------
    def create_file(self, session_id, file_name, permission="private"):
        username = self._session(session_id)["username"]
        validate_file_name(file_name)
        level = normalize_level(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, or private.")
        file_id = make_file_id(username, file_name)
        if self.storage.exists(username, file_id):
            raise FSError("File already exists.")

        def action():
            self.storage.write_replicas(username, file_id, "")
            self.permissions.set_level(file_id, level)

        self._check_access(username, username, file_id, "write")
        self._locked_operation(file_id, "CREATE", username, action)
        logger.log_operation(username, "CREATE_FILE", file_id, "success",
                             f"permission={level}")
        return username

    def read_file(self, session_id, file_name):
        owner = self.authorize(session_id, file_name, "read")
        username = self._session(session_id)["username"]
        file_id = make_file_id(owner, file_name)
        text, statuses = self.storage.read_with_recovery(owner, file_id)
        recovered = sorted(s for s, st in statuses.items() if st == "recovered")
        if recovered:
            logger.log_operation(username, "RECOVER_REPLICA", file_id, "success",
                                 f"servers={','.join(recovered)}")
        logger.log_operation(username, "READ_FILE", file_id, "success", "source=server")
        return text

    def write_file(self, session_id, file_name, content):
        owner = self.authorize(session_id, file_name, "write")
        username = self._session(session_id)["username"]
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        file_id = make_file_id(owner, file_name)
        self._locked_operation(
            file_id, "WRITE", username,
            lambda: self.storage.write_replicas(owner, file_id, content),
        )
        logger.log_operation(username, "WRITE_FILE", file_id, "success", f"size={size}")
        return owner

    def delete_file(self, session_id, file_name):
        owner = self.authorize(session_id, file_name, "delete")
        username = self._session(session_id)["username"]
        file_id = make_file_id(owner, file_name)

        def action():
            self.storage.delete_replicas(owner, file_id)
            self.permissions.remove(file_id)

        self._locked_operation(file_id, "DELETE", username, action)
        logger.log_operation(username, "DELETE_FILE", file_id, "success")
        return owner

    def search_files(self, session_id, keyword):
        username = self._session(session_id)["username"]
        kw = keyword.lower()
        results = []
        for file_id, info in sorted(self.storage.scan_files().items()):
            if kw not in info["name"].lower():
                continue
            if not self._readable(username, info["owner"], file_id):
                continue
            results.append({
                "file_id": file_id,
                "owner": info["owner"],
                "name": info["name"],
                "servers": info["servers"],
                "size": info["size"],
                "permission": self.permissions.get_level(file_id),
            })
        logger.log_operation(username, "SEARCH_FILES", keyword, "success",
                             f"count={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        username = self._session(session_id)["username"]
        target = owner or username
        results = []
        total = len(self.storage.servers)
        for file_id, info in sorted(self.storage.scan_files().items()):
            if info["owner"] != target:
                continue
            if not self._readable(username, info["owner"], file_id):
                continue
            replicas = len(info["servers"])
            results.append({
                "file_id": file_id,
                "owner": info["owner"],
                "name": info["name"],
                "servers": info["servers"],
                "size": info["size"],
                "permission": self.permissions.get_level(file_id),
                "replicas": replicas,
                "health": "healthy" if replicas >= total else "degraded",
            })
        logger.log_operation(username, "LIST_FILES", target, "success",
                             f"count={len(results)}")
        return results

    def integrity_check(self, session_id):
        username = self._session(session_id)["username"]
        reports = self.storage.integrity_report()
        logger.log_operation(username, "INTEGRITY_CHECK", "-", "success",
                             f"files={len(reports)}")
        return reports

    # ----- system management -------------------------------------------
    def system_status(self):
        active = self.sessions.list_active()
        files = self.storage.scan_files()
        servers = []
        for server in self.storage.servers:
            servers.append({
                "name": server,
                "status": "online" if self.storage.is_available(server) else "offline",
                "files": sum(1 for info in files.values() if server in info["servers"]),
            })
        distribution = [{"file_id": fid, "servers": info["servers"]}
                        for fid, info in sorted(files.items())]
        return {
            "active_sessions": active,
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "files": distribution,
        }

    def init_system(self):
        config.ensure_directories()
        logger.log_operation("system", "INIT", "-", "success")

    def cleanup_system(self):
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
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
        config.ensure_directories()
        logger.log_operation("system", "CLEANUP", "-", "success")


def config_time():
    import time
    return time.time()
