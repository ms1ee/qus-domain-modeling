"""Proxy server: authenticates users, enforces permissions, coordinates storage, queueing and logging."""

import contextlib
import os
import shutil
import uuid
from datetime import datetime

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    REPLICA_COUNT,
    SERVERS_DIR,
    DFSError,
    ensure_default_config,
    ensure_layout,
    load_system_config,
    load_users,
)
from distributed_fs.locks import FileLock
from distributed_fs.logger import OperationLogger
from distributed_fs.opqueue import OperationQueue
from distributed_fs.permissions import PermissionManager
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager

BUSY_MESSAGE = "File is being written by another process. Please retry later."
MAX_NAME_LENGTH = 200


def _now_iso():
    return datetime.now().isoformat(timespec="milliseconds")


class Proxy:
    def __init__(self):
        ensure_default_config()
        self.system_config = load_system_config()
        self.timeout = self.system_config["operation_timeout"]
        self.max_file_size = self.system_config["max_file_size"]
        self.users = load_users()
        self.logger = OperationLogger()
        self.permissions = PermissionManager()
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.queue = OperationQueue()
        self.storage.ensure_layout()

    # ----- helpers ----------------------------------------------------------------

    def _session(self, session_id):
        entry = self.sessions.get(session_id) if session_id else None
        if entry is None or entry.get("login_status") != "online":
            raise DFSError("Please login first.")
        return entry

    @staticmethod
    def _validate_name(file_name):
        name = (file_name or "").strip()
        if (not name or len(name) > MAX_NAME_LENGTH or name in (".", "..")
                or any(ch in name for ch in "/\\\x00")):
            raise DFSError("Invalid file name.")
        return name

    def _resolve(self, user, name):
        """Find the current user's file first, then another user's file of the same name."""
        owners = [user] + sorted(other for other in self.users if other != user)
        for owner in owners:
            identifier = f"{owner}_{name}"
            if self.storage.exists(owner, identifier):
                return owner, identifier
        raise DFSError("File not found.")

    def _check(self, user, owner, identifier, operation):
        level = self.permissions.get_level(identifier)
        allowed = self.permissions.is_allowed(user, owner, level, operation)
        verdict = "GRANTED" if allowed else "DENIED"
        self.logger.log(user, "PERMISSION_CHECK", f"{identifier} ({operation})", verdict, level, verdict)
        if not allowed:
            raise DFSError("Permission denied.")
        return level

    def _describe(self, owner, identifier):
        info = self.storage.file_info(owner, identifier)
        if info is None:
            return None
        info["permission"] = self.permissions.get_level(identifier)
        info["replicas"] = f"{len(info['servers'])}/{REPLICA_COUNT}"
        info["created"] = datetime.fromtimestamp(info["created"]).isoformat(timespec="seconds")
        return info

    @contextlib.contextmanager
    def _write_lock(self, identifier):
        lock = FileLock(f"file:{identifier}", owner=str(os.getpid()), timeout=self.timeout)
        if not lock.acquire(wait=0.0):
            raise DFSError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _execute(self, user, operation_type, target, handler, client_id=None, failure_operation=None):
        """Wrap an operation in a request/response record stored in the temp/ operation queue."""
        request = {
            "request_id": uuid.uuid4().hex,
            "operation_type": operation_type,
            "user_id": user or "-",
            "target_file": target or "-",
            "timestamp": _now_iso(),
        }
        queue_path = self.queue.enqueue(client_id or "-", operation_type, target or "-", request)
        try:
            message, data = handler()
        except (DFSError, OSError) as exc:
            text = exc.message if isinstance(exc, DFSError) else f"I/O error: {exc}"
            response = {"request_id": request["request_id"], "status_code": 1,
                        "message": text, "data": None}
            self.queue.complete(queue_path, response)
            self.logger.log(user, failure_operation or operation_type, target or "-", f"FAILED: {text}")
            raise DFSError(text)
        response = {"request_id": request["request_id"], "status_code": 0,
                    "message": message, "data": data}
        self.queue.complete(queue_path, response)
        self.logger.log(user, operation_type, target or "-", "SUCCESS")
        return response

    # ----- session operations -------------------------------------------------------

    def login(self, username, password):
        def handler():
            if username not in self.users or self.users[username] != password:
                raise DFSError("Invalid username or password.")
            session = self.sessions.login(username)
            return f"Login successful. Welcome, {username} ({session['client_id']}).", session

        return self._execute(username, "LOGIN_SUCCESS", None, handler, failure_operation="LOGIN_FAILED")

    def logout(self, session_id):
        entry = self._session(session_id)

        def handler():
            self.sessions.logout(session_id)
            return "Logged out.", None

        return self._execute(entry["username"], "LOGOUT", None, handler, client_id=entry["client_id"])

    # ----- file operations ------------------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        entry = self._session(session_id)
        user = entry["username"]

        def handler():
            name = self._validate_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise DFSError("Invalid permission level. Use full, writable, readonly or private.")
            identifier = f"{user}_{name}"
            if self.storage.exists(user, identifier):
                raise DFSError("File already exists.")
            with self._write_lock(identifier):
                self.storage.write_all(user, identifier, "")
                self.permissions.set_level(identifier, permission)
            return "File created successfully.", self._describe(user, identifier)

        return self._execute(user, "CREATE_FILE", file_name, handler, client_id=entry["client_id"])

    def write_file(self, session_id, file_name, content):
        entry = self._session(session_id)
        user = entry["username"]

        def handler():
            name = self._validate_name(file_name)
            text = content or ""
            if len(text.encode("utf-8")) > self.max_file_size:
                raise DFSError(f"File exceeds the size limit of {self.max_file_size} bytes.")
            owner, identifier = self._resolve(user, name)
            self._check(user, owner, identifier, "write")
            with self._write_lock(identifier):
                self.storage.write_all(owner, identifier, text)
            return "File written successfully.", self._describe(owner, identifier)

        return self._execute(user, "WRITE_FILE", file_name, handler, client_id=entry["client_id"])

    def read_with_details(self, session_id, file_name):
        entry = self._session(session_id)
        user = entry["username"]

        def handler():
            name = self._validate_name(file_name)
            owner, identifier = self._resolve(user, name)
            level = self._check(user, owner, identifier, "read")
            content = self.storage.read_content(owner, identifier)
            details = self._describe(owner, identifier) or {}
            details["content"] = content
            details["permission"] = level
            return "File read successfully.", details

        return self._execute(user, "READ_FILE", file_name, handler, client_id=entry["client_id"])

    def read_file(self, session_id, file_name):
        """Return the file content as a string."""
        return self.read_with_details(session_id, file_name)["data"]["content"]

    def delete_file(self, session_id, file_name):
        entry = self._session(session_id)
        user = entry["username"]

        def handler():
            name = self._validate_name(file_name)
            owner, identifier = self._resolve(user, name)
            self._check(user, owner, identifier, "delete")
            if len(self.storage.healthy_servers()) < len(self.storage.server_names):
                raise DFSError("Cannot delete while a storage server is unavailable.")
            with self._write_lock(identifier):
                removed = self.storage.delete_all(owner, identifier)
            self.permissions.remove(identifier)
            return "File deleted successfully.", {"identifier": identifier, "removed_replicas": removed}

        return self._execute(user, "DELETE_FILE", file_name, handler, client_id=entry["client_id"])

    def search(self, session_id, keyword):
        entry = self._session(session_id)
        user = entry["username"]

        def handler():
            needle = (keyword or "").strip()
            if not needle:
                raise DFSError("Please provide a keyword to search.")
            matches = []
            for info in sorted(self.storage.file_index().values(), key=lambda i: i["identifier"]):
                if needle.lower() not in info["name"].lower():
                    continue
                level = self.permissions.get_level(info["identifier"])
                if not self.permissions.is_allowed(user, info["owner"], level, "read"):
                    continue
                described = self._describe(info["owner"], info["identifier"])
                if described:
                    matches.append(described)
            return f"Found {len(matches)} matching file(s).", {"keyword": needle, "matches": matches}

        return self._execute(user, "SEARCH_FILE", keyword, handler, client_id=entry["client_id"])

    def list_files(self, session_id, target_user=None):
        entry = self._session(session_id)
        user = entry["username"]

        def handler():
            owner_filter = target_user or user
            if owner_filter not in self.users:
                raise DFSError(f"Unknown user: {owner_filter}.")
            files = []
            for info in sorted(self.storage.file_index().values(), key=lambda i: i["identifier"]):
                if info["owner"] != owner_filter:
                    continue
                level = self.permissions.get_level(info["identifier"])
                if owner_filter != user and not self.permissions.is_allowed(user, owner_filter, level, "read"):
                    continue
                described = self._describe(info["owner"], info["identifier"])
                if described:
                    files.append(described)
            return f"{len(files)} file(s) listed for {owner_filter}.", {"owner": owner_filter, "files": files}

        return self._execute(user, "LIST_FILES", target_user or "-", handler, client_id=entry["client_id"])

    def integrity(self, session_id):
        entry = self._session(session_id)
        user = entry["username"]

        def handler():
            report = self.storage.integrity_check()
            return f"Integrity check complete: {len(report)} file(s) checked.", {"report": report}

        return self._execute(user, "INTEGRITY_CHECK", "-", handler, client_id=entry["client_id"])

    # ----- system operations ------------------------------------------------------------

    def status(self):
        index = self.storage.file_index()
        files = []
        for info in sorted(index.values(), key=lambda i: i["identifier"]):
            described = self._describe(info["owner"], info["identifier"])
            if described:
                files.append(described)
        return {
            "clients": self.sessions.active(),
            "servers": self.storage.server_status(),
            "files": files,
            "pending_operations": len(self.queue.pending()),
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "max_clients": self.system_config["max_clients"],
            "cache_capacity_limit": self.system_config["cache_size"],
            "operation_timeout": self.timeout,
            "max_file_size": self.max_file_size,
        }

    def init_system(self):
        ensure_default_config()
        self.storage.ensure_layout()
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
        ensure_layout()
        self.storage.ensure_layout()
        return "System cleaned up."
