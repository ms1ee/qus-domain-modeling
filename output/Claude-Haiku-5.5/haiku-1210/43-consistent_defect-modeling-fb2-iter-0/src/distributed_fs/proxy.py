"""Proxy server: sessions, permissions, concurrency control and storage."""
import os
import re
import shutil
from contextlib import contextmanager
from datetime import datetime

from distributed_fs.config_manager import ConfigManager
from distributed_fs.errors import (
    FileBusyError,
    FileExistsFSError,
    FileNotFoundFSError,
    FSError,
    SessionError,
    ValidationError,
)
from distributed_fs.file_lock import STATE_LOCK_WAIT_SECONDS, FileLock, state_lock
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVER_NAMES,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_base_dirs,
)
from distributed_fs.permissions import (
    DEFAULT_LEVEL,
    AccessController,
    is_allowed,
    normalize_level,
)
from distributed_fs.session_manager import SessionManager
from distributed_fs.storage import FileIndex, StorageCluster, sha256_bytes

NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def validate_file_name(name):
    if not name or not NAME_PATTERN.match(name) or name in (".", ".."):
        raise ValidationError("Invalid file name. Use letters, digits, '.', '_' or '-'.")
    return name


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        self.config = ConfigManager()
        self.config.ensure_defaults()
        self.system_config = self.config.load_system()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionManager(self.max_clients, self.timeout)
        self.index = FileIndex()
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.access = AccessController(self.config)
        self.queue = OperationQueue(self.timeout)

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            raise SessionError()
        return record

    def _resolve(self, username, name):
        """Find a file: the user's own file first, then another user's file."""
        index = self.index.load()
        own = f"{username}_{name}"
        if own in index:
            return own, index[own]
        for file_id in sorted(index):
            if index[file_id].get("name") == name:
                return file_id, index[file_id]
        raise FileNotFoundFSError()

    def _mutate_state(self, mutator):
        """Apply mutator(index, permissions) under the global state lock."""
        lock = state_lock(self.timeout)
        if not lock.acquire(wait_seconds=STATE_LOCK_WAIT_SECONDS):
            raise FSError("System is busy, please retry later.")
        try:
            index = self.index.load()
            permissions = self.config.load_permissions()
            result = mutator(index, permissions)
            self.index.save(index)
            self.config.save_permissions(permissions)
            return result
        finally:
            lock.release()

    @contextmanager
    def _exclusive(self, file_id, client_id, operation):
        """Serialize writers of one file and record the operation in its queue."""
        entry_id = self.queue.enqueue(file_id, client_id, operation)
        lock = FileLock(os.path.join(TEMP_DIR, f"{file_id}.lock"),
                        stale_after=self.timeout, owner=client_id)
        if not lock.try_acquire():
            self.queue.complete(file_id, entry_id, "rejected")
            raise FileBusyError()
        status = "failed"
        try:
            yield
            status = "done"
        finally:
            lock.release()
            self.queue.complete(file_id, entry_id, status)

    # -------------------------------------------------------- session / login

    def login(self, username, password, client_id):
        users = self.config.load_users()
        user = users.get(username)
        if user is None or user.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "-", "-", "failed: invalid credentials")
            raise FSError("Login failed: invalid username or password.")
        try:
            session_id = self.sessions.create_session(username, client_id)
        except FSError as error:
            log_operation(username, "LOGIN_FAILED", "-", "-", "-", f"failed: {error}")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "-", "-", "success")
        return session_id

    def logout(self, session_id):
        record = self._session(session_id)
        self.sessions.remove_session(session_id)
        log_operation(record["username"], "LOGOUT", "-", "-", "-", "success")

    # ------------------------------------------------------------ file ops

    def create_file(self, session_id, file_name, permission=DEFAULT_LEVEL):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        level = normalize_level(permission)
        file_id = f"{user}_{file_name}"
        with self._exclusive(file_id, session["client_id"], "CREATE_FILE"):
            if file_id in self.index.load():
                raise FileExistsFSError()
            data = b""
            servers = self.storage.write_replicas(user, file_id, data)
            now = _now_iso()

            def mutate(index, permissions):
                index[file_id] = {
                    "name": file_name,
                    "owner": user,
                    "created_at": now,
                    "modified_at": now,
                    "size": 0,
                    "sha256": sha256_bytes(data),
                    "replicas": servers,
                }
                permissions[file_id] = level

            self._mutate_state(mutate)
        log_operation(user, "CREATE_FILE", file_id, level, "allowed", "success")
        return file_id

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        file_id, record = self._resolve(user, file_name)
        level = self.access.verify(user, record["owner"], file_id, "read", "READ_FILE")
        data = self.storage.read_verified(record["owner"], file_id, record.get("sha256"))
        log_operation(user, "READ_FILE", file_id, level, "allowed", "success")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        file_id, record = self._resolve(user, file_name)
        level = self.access.verify(user, record["owner"], file_id, "write", "WRITE_FILE")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise ValidationError(
                f"File exceeds the {self.max_file_size // 1024}KB size limit.")
        with self._exclusive(file_id, session["client_id"], "WRITE_FILE"):
            servers = self.storage.write_replicas(record["owner"], file_id, data)
            sha = sha256_bytes(data)
            now = _now_iso()

            def mutate(index, permissions):
                entry = index.get(file_id)
                if entry is None:
                    raise FileNotFoundFSError()
                entry.update(size=len(data), sha256=sha, replicas=servers, modified_at=now)

            self._mutate_state(mutate)
        log_operation(user, "WRITE_FILE", file_id, level, "allowed", "success")
        return file_id

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        file_id, record = self._resolve(user, file_name)
        level = self.access.verify(user, record["owner"], file_id, "delete", "DELETE_FILE")
        with self._exclusive(file_id, session["client_id"], "DELETE_FILE"):
            self.storage.delete_replicas(record["owner"], file_id)

            def mutate(index, permissions):
                index.pop(file_id, None)
                permissions.pop(file_id, None)

            self._mutate_state(mutate)
        log_operation(user, "DELETE_FILE", file_id, level, "allowed", "success")
        return file_id

    def search_files(self, session_id, keyword):
        user = self._session(session_id)["username"]
        needle = keyword.lower()
        index = self.index.load()
        permissions = self.config.load_permissions()
        results = []
        for file_id in sorted(index):
            record = index[file_id]
            if needle not in record.get("name", "").lower():
                continue
            level = permissions.get(file_id, DEFAULT_LEVEL)
            if not is_allowed(user, record["owner"], level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "owner": record["owner"],
                "name": record["name"],
                "permission": level,
                "locations": self.storage.locate(record["owner"], file_id),
            })
        log_operation(user, "SEARCH_FILES", keyword, "-", "-", f"{len(results)} matches")
        return results

    def list_files(self, session_id, owner=None):
        user = self._session(session_id)["username"]
        target = owner or user
        index = self.index.load()
        permissions = self.config.load_permissions()
        results = []
        for file_id in sorted(index):
            record = index[file_id]
            if record.get("owner") != target:
                continue
            level = permissions.get(file_id, DEFAULT_LEVEL)
            if not is_allowed(user, record["owner"], level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "name": record["name"],
                "owner": record["owner"],
                "permission": level,
                "size": record.get("size", 0),
                "replicas": self.storage.replica_states(
                    record["owner"], file_id, record.get("sha256")),
            })
        log_operation(user, "LIST_FILES", target, "-", "-", f"{len(results)} files")
        return results

    # ----------------------------------------------------- system operations

    def integrity_check(self):
        index = self.index.load()
        reports = []
        for file_id in sorted(index):
            record = index[file_id]
            reports.append(self.storage.verify_file(
                record["owner"], file_id, record.get("sha256")))
        log_operation("system", "INTEGRITY_CHECK", "-", "-", "-", f"{len(reports)} files checked")
        return reports

    def system_status(self):
        index = self.index.load()
        distribution = {s: 0 for s in SERVER_NAMES}
        for record in index.values():
            for server in record.get("replicas", []):
                if server in distribution:
                    distribution[server] += 1
        health = self.storage.health()
        servers = [{"server": s, "health": health[s], "files": distribution[s]}
                   for s in SERVER_NAMES]
        return {
            "active_sessions": self.sessions.count_active(),
            "max_clients": self.max_clients,
            "servers": servers,
            "total_files": len(index),
        }

    def init_system(self):
        ensure_base_dirs()
        self.config.ensure_defaults()
        log_operation("system", "INIT_SYSTEM", "-", "-", "-", "success")

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_base_dirs()
        log_operation("system", "CLEANUP", "-", "-", "-", "success")
