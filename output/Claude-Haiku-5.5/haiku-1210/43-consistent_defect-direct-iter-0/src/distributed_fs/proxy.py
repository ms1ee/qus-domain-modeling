"""Proxy layer: authentication, sessions, permissions, concurrency and storage."""
import os
import shutil
import time
import uuid
from collections import Counter
from contextlib import contextmanager

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_directories,
    load_json,
    load_system_config,
    load_users,
    save_json,
)
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock
from distributed_fs.logger import log_event
from distributed_fs.permission import CREATE_PERMISSIONS, PermissionManager
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager

INVALID_NAME_CHARS = set('/\\:*?"<>|')
MAX_NAME_LENGTH = 128
LOCK_WAIT_SECONDS = 0.2
QUEUE_HISTORY_LIMIT = 100


class Proxy:
    def __init__(self):
        ensure_directories()
        self.system_config = load_system_config()
        self.max_file_size = int(self.system_config["max_file_size"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.permissions = PermissionManager()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_name(name):
        if (
            not name
            or name in (".", "..")
            or len(name) > MAX_NAME_LENGTH
            or any(ch in INVALID_NAME_CHARS for ch in name)
        ):
            raise FSError("Invalid file name.")

    def _session_info(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            raise FSError("Not logged in. Please login first.")
        return record

    @contextmanager
    def _file_lock(self, file_id):
        lock = FileLock(
            os.path.join(TEMP_DIR, f"{file_id}.lock"), timeout=self.operation_timeout
        )
        if not lock.acquire(wait=LOCK_WAIT_SECONDS):
            raise FSError("File is being written by another process, please retry later.")
        try:
            yield
        finally:
            lock.release()

    @staticmethod
    def _queue_path(file_id):
        return os.path.join(TEMP_DIR, f"queue_{file_id}.json")

    def _queue_add(self, file_id, client_id, username, operation):
        path = self._queue_path(file_id)
        data = load_json(path, {"file": file_id, "entries": []})
        entry_id = uuid.uuid4().hex
        data.setdefault("entries", []).append({
            "entry_id": entry_id,
            "client_id": client_id,
            "user": username,
            "operation": operation,
            "timestamp": time.time(),
            "status": "pending",
        })
        data["entries"] = data["entries"][-QUEUE_HISTORY_LIMIT:]
        save_json(path, data)
        return entry_id

    def _queue_done(self, file_id, entry_id):
        path = self._queue_path(file_id)
        data = load_json(path, {"file": file_id, "entries": []})
        for entry in data.get("entries", []):
            if entry.get("entry_id") == entry_id:
                entry["status"] = "completed"
                entry["completed_at"] = time.time()
        save_json(path, data)

    def _resolve(self, username, file_name):
        """Find the current user's file first, then another user's file of that name."""
        own_id = f"{username}_{file_name}"
        if self.storage.exists(username, own_id):
            return username, own_id
        for owner in self.storage.list_owners():
            if owner == username:
                continue
            file_id = f"{owner}_{file_name}"
            if self.storage.exists(owner, file_id):
                return owner, file_id
        return None

    def _describe(self, owner, file_id):
        return {
            "owner": owner,
            "name": file_id[len(owner) + 1:],
            "file_id": file_id,
            "permission": self.permissions.get_level(file_id),
            "replicas": self.storage.replica_names(owner, file_id),
        }

    def _check_replicas(self, owner, file_id):
        total = len(self.storage.server_names)
        copies = self.storage.inspect(owner, file_id)
        present = {name: content for name, content in copies.items() if content is not None}
        if not present:
            status = "lost"
        elif len(set(present.values())) > 1:
            status = "inconsistent"
        elif len(present) < total:
            status = "degraded"
        else:
            status = "consistent"

        repaired = []
        if present and status != "consistent":
            majority = Counter(present.values()).most_common(1)[0][0]
            for name in self.storage.healthy_servers():
                if copies.get(name) != majority:
                    self.storage.write_replica(name, owner, file_id, majority)
                    repaired.append(name)
        return {
            "file_id": file_id,
            "owner": owner,
            "name": file_id[len(owner) + 1:],
            "replicas": f"{len(present)}/{total}",
            "status": status,
            "repaired": repaired,
        }

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        users = load_users()
        if username not in users or users.get(username) != password:
            log_event(username, "LOGIN_FAILED", "-", "failure", "invalid credentials")
            raise FSError("Invalid username or password.")
        session_id = self.sessions.create(username, client_id)
        if session_id is None:
            log_event(username, "LOGIN_FAILED", "-", "failure", "maximum clients reached")
            raise FSError("Maximum number of clients reached.")
        log_event(username, "LOGIN_SUCCESS", "-", "success", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            return
        self.sessions.remove(session_id)
        log_event(record["username"], "LOGOUT", "-", "success", f"client={record['client_id']}")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        record = self._session_info(session_id)
        user = record["username"]
        self._validate_name(file_name)
        permission = (permission or "").lower()
        if permission not in CREATE_PERMISSIONS:
            raise FSError("Invalid permission. Use writable, readonly, or private.")
        file_id = f"{user}_{file_name}"
        with self._file_lock(file_id):
            if self.storage.exists(user, file_id):
                raise FSError("File already exists.")
            entry = self._queue_add(file_id, record["client_id"], user, "CREATE")
            self.storage.write(user, file_id, "")
            self.permissions.set_level(file_id, permission)
            self._queue_done(file_id, entry)
        log_event(user, "CREATE_FILE", file_id, "success", f"permission={permission}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        record = self._session_info(session_id)
        user = record["username"]
        self._validate_name(file_name)
        location = self._resolve(user, file_name)
        if location is None:
            raise FSError("File not found.")
        owner, file_id = location
        if not self.permissions.check(user, owner, file_id, "read"):
            raise FSError("Permission denied.")
        content = self.storage.read(owner, file_id)
        log_event(user, "READ_FILE", file_id, "success")
        return content

    def write_file(self, session_id, file_name, content):
        record = self._session_info(session_id)
        user = record["username"]
        self._validate_name(file_name)
        if len(content.encode("utf-8")) > self.max_file_size:
            raise FSError(f"File exceeds the maximum size of {self.max_file_size // 1000}KB.")
        location = self._resolve(user, file_name)
        if location is None:
            raise FSError("File not found.")
        owner, file_id = location
        if not self.permissions.check(user, owner, file_id, "write"):
            raise FSError("Permission denied.")
        with self._file_lock(file_id):
            entry = self._queue_add(file_id, record["client_id"], user, "WRITE")
            self.storage.write(owner, file_id, content)
            self._queue_done(file_id, entry)
        log_event(user, "WRITE_FILE", file_id, "success")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        record = self._session_info(session_id)
        user = record["username"]
        self._validate_name(file_name)
        location = self._resolve(user, file_name)
        if location is None:
            raise FSError("File not found.")
        owner, file_id = location
        if not self.permissions.check(user, owner, file_id, "delete"):
            raise FSError("Permission denied.")
        with self._file_lock(file_id):
            entry = self._queue_add(file_id, record["client_id"], user, "DELETE")
            self.storage.delete(owner, file_id)
            self.permissions.remove(file_id)
            self._queue_done(file_id, entry)
        log_event(user, "DELETE_FILE", file_id, "success")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        record = self._session_info(session_id)
        user = record["username"]
        needle = keyword.lower()
        results = []
        for owner in self.storage.list_owners():
            for file_id in self.storage.list_files(owner):
                if not file_id.startswith(owner + "_"):
                    continue
                name = file_id[len(owner) + 1:]
                if needle not in name.lower():
                    continue
                if not self.permissions.is_allowed(user, owner, file_id, "read"):
                    continue
                results.append(self._describe(owner, file_id))
        log_event(user, "SEARCH", keyword, "success", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        record = self._session_info(session_id)
        user = record["username"]
        target = owner or user
        if owner is not None:
            self._validate_name(owner)
        results = []
        for file_id in self.storage.list_files(target):
            if not file_id.startswith(target + "_"):
                continue
            if not self.permissions.is_allowed(user, target, file_id, "read"):
                continue
            results.append(self._describe(target, file_id))
        log_event(user, "LIST_FILES", target, "success", f"files={len(results)}")
        return results

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def integrity_check(self):
        results = []
        for owner in self.storage.list_owners():
            for file_id in self.storage.list_files(owner):
                if file_id.startswith(owner + "_"):
                    results.append(self._check_replicas(owner, file_id))
        return results

    def status(self):
        distribution = {}
        for owner in self.storage.list_owners():
            for file_id in self.storage.list_files(owner):
                if file_id.startswith(owner + "_"):
                    distribution[file_id] = self.storage.replica_names(owner, file_id)
        return {
            "active_sessions": self.sessions.active_count(),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.health_status(),
            "distribution": distribution,
        }

    def init_system(self):
        ensure_directories()
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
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
        ensure_directories()
        log_event("-", "CLEANUP", "-", "success")
        return "System cleaned up."
