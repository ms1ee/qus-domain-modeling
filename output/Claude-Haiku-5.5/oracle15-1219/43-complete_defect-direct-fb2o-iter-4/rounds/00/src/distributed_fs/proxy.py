"""Proxy server: the single entry point for all file operations.

It authenticates sessions, enforces permissions, coordinates concurrency
with file locks, keeps the file metadata index and talks to the replicated
storage servers.
"""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs.auth import SessionStore, authenticate
from distributed_fs.config import ensure_config, load_system_config, load_users
from distributed_fs.errors import AuthError, FileBusyError, FSError, PermissionDenied, SessionError
from distributed_fs.jsonstore import load_json, save_json
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    METADATA_FILE,
    SERVERS_DIR,
    ensure_layout,
    server_dir,
)
from distributed_fs.permissions import PERMISSIONS, can_access, check_permission
from distributed_fs.storage import ReplicaStore, sha256_bytes

DEFAULT_MAX_FILE_BYTES = 500 * 1024
MAX_NAME_LENGTH = 128
INVALID_NAME_CHARS = set('/\\:*?"<>|')
FILE_BUSY_MESSAGE = "File is being written by another process, retry later."
SYSTEM_BUSY_MESSAGE = "System is busy, retry later."


def validate_file_name(name):
    if (not name or len(name) > MAX_NAME_LENGTH or name.startswith(".")
            or any(c in INVALID_NAME_CHARS for c in name)
            or any(ord(c) < 32 for c in name)):
        raise FSError("Invalid file name.")


class Proxy:
    def __init__(self):
        ensure_layout()
        ensure_config()
        self.system_config = load_system_config()
        self.servers = [str(s) for s in self.system_config["storage_servers"]]
        for name in self.servers:
            os.makedirs(server_dir(name), exist_ok=True)
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_bytes = int(self.system_config.get("max_file_size_bytes",
                                                         DEFAULT_MAX_FILE_BYTES))
        self.store = ReplicaStore(self.servers)
        self.sessions = SessionStore(self.system_config["max_clients"], self.timeout)

    # ------------------------------------------------------------------
    # Session and locking helpers
    # ------------------------------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise SessionError("Not logged in. Use: login <username> <password>")
        session = self.sessions.get(session_id)
        if session is None:
            raise SessionError("Session is not valid. Please login again.")
        return session

    @contextmanager
    def _lock(self, resource, wait, busy_message):
        lock = FileLock(resource, self.timeout)
        if not lock.acquire(blocking_wait=wait):
            raise FileBusyError(busy_message)
        try:
            yield
        finally:
            lock.release()

    def _file_lock(self, ident):
        return self._lock(f"file:{ident}", 0.0, FILE_BUSY_MESSAGE)

    def _meta_lock(self):
        return self._lock("metadata", 5.0, SYSTEM_BUSY_MESSAGE)

    def _run(self, session, op, target, func):
        """Run a file operation with queue bookkeeping and operation logging."""
        user = session["username"]
        queue_path = OperationQueue.enqueue(session["client_id"], op, target)
        try:
            result = func()
        except PermissionDenied:
            OperationQueue.complete(queue_path, "DENIED")
            log_operation(user, op, target, "DENIED", "Permission denied.")
            raise
        except FSError as exc:
            OperationQueue.complete(queue_path, "FAILED")
            log_operation(user, op, target, "FAILED", str(exc))
            raise
        OperationQueue.complete(queue_path, "DONE")
        log_operation(user, op, target, "SUCCESS")
        return result

    # ------------------------------------------------------------------
    # Metadata index helpers
    # ------------------------------------------------------------------
    def _load_index(self):
        data = load_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_index(self, index):
        save_json(METADATA_FILE, index)

    @staticmethod
    def _resolve(index, user, file_name):
        own = f"{user}_{file_name}"
        if own in index:
            return own
        for ident in sorted(index):
            if index[ident].get("file_name") == file_name:
                return ident
        return None

    def _find(self, user, file_name):
        index = self._load_index()
        ident = self._resolve(index, user, file_name)
        if ident is None:
            raise FSError("File not found.")
        return ident, index[ident]

    def _new_meta(self, ident, owner, file_name, permission, data):
        now = time.time()
        return {
            "identifier": ident,
            "owner": owner,
            "file_name": file_name,
            "permission": permission,
            "size": len(data),
            "checksum": sha256_bytes(data),
            "created": now,
            "updated": now,
            "replicas": list(self.servers),
        }

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------
    def login(self, username, password, client_id="client"):
        if not authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", None, "FAILED", "invalid credentials")
            raise AuthError("Invalid username or password.")
        try:
            session_id = self.sessions.open(username, client_id)
        except SessionError as exc:
            log_operation(username, "LOGIN_FAILED", None, "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", client_id, "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.close(session_id)
        log_operation(session["username"], "LOGOUT", None, "SUCCESS",
                      f"client={session['client_id']}")
        return "Logged out."

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if permission not in PERMISSIONS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        ident = f"{user}_{file_name}"

        def do():
            with self._file_lock(ident):
                with self._meta_lock():
                    index = self._load_index()
                    if ident in index:
                        raise FSError("File already exists.")
                    if not self.store.write(user, ident, b""):
                        raise FSError("No storage server is available.")
                    index[ident] = self._new_meta(ident, user, file_name, permission, b"")
                    self._save_index(index)
            return "File created successfully."

        return self._run(session, "CREATE_FILE", file_name, do)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)

        def do():
            ident, meta = self._find(user, file_name)
            if not check_permission(user, meta["owner"], file_name, meta["permission"], "read"):
                raise PermissionDenied()
            checksum = meta.get("checksum")
            data = self.store.read(meta["owner"], ident, checksum)
            # Automatic recovery of unavailable/corrupt replicas, only when no
            # write is in progress for this file.
            lock = FileLock(f"file:{ident}", self.timeout)
            if lock.acquire(blocking_wait=0.0):
                try:
                    self.store.repair(meta["owner"], ident, checksum)
                finally:
                    lock.release()
            if data is None:
                raise FSError("No healthy replica available for this file.")
            return data.decode("utf-8", errors="replace")

        return self._run(session, "READ_FILE", file_name, do)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_bytes:
            raise FSError("File exceeds the 500KB size limit.")

        def do():
            ident, meta = self._find(user, file_name)
            if not check_permission(user, meta["owner"], file_name, meta["permission"], "write"):
                raise PermissionDenied()
            with self._file_lock(ident):
                with self._meta_lock():
                    index = self._load_index()
                    if ident not in index:
                        raise FSError("File not found.")
                    if not self.store.write(meta["owner"], ident, data):
                        raise FSError("No storage server is available.")
                    updated = index[ident]
                    updated["size"] = len(data)
                    updated["checksum"] = sha256_bytes(data)
                    updated["updated"] = time.time()
                    self._save_index(index)
            return "File written successfully."

        return self._run(session, "WRITE_FILE", file_name, do)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)

        def do():
            ident, meta = self._find(user, file_name)
            if not check_permission(user, meta["owner"], file_name, meta["permission"], "delete"):
                raise PermissionDenied()
            with self._file_lock(ident):
                with self._meta_lock():
                    index = self._load_index()
                    if ident not in index:
                        raise FSError("File not found.")
                    self.store.delete(meta["owner"], ident)
                    index.pop(ident, None)
                    self._save_index(index)
            return "File deleted successfully."

        return self._run(session, "DELETE_FILE", file_name, do)

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        if not keyword:
            raise FSError("Search keyword is required.")

        def do():
            index = self._load_index()
            needle = keyword.lower()
            results = []
            for ident in sorted(index):
                meta = index[ident]
                if needle not in meta["file_name"].lower():
                    continue
                if not can_access(user, meta["owner"], meta["permission"], "read"):
                    continue
                locations = [s for s in self.servers
                             if self.store.has(s, meta["owner"], ident)]
                results.append({
                    "identifier": ident,
                    "owner": meta["owner"],
                    "file_name": meta["file_name"],
                    "permission": meta["permission"],
                    "locations": locations,
                })
            return results

        return self._run(session, "SEARCH_FILES", keyword, do)

    def list_files(self, session_id, target_user=None):
        session = self._session(session_id)
        user = session["username"]
        target = target_user or user

        def do():
            if target not in load_users():
                raise FSError(f"Unknown user: {target}")
            index = self._load_index()
            entries = []
            for ident in sorted(index):
                meta = index[ident]
                if meta["owner"] != target:
                    continue
                entries.append({
                    "identifier": ident,
                    "file_name": meta["file_name"],
                    "owner": target,
                    "permission": meta["permission"],
                    "size": meta.get("size", 0),
                    "can_read": can_access(user, target, meta["permission"], "read"),
                    "can_write": can_access(user, target, meta["permission"], "write"),
                    "replicas": self.store.presence(target, ident),
                })
            return entries

        return self._run(session, "LIST_FILES", target, do)

    def integrity(self, session_id):
        session = self._session(session_id)

        def do():
            index = self._load_index()
            report = []
            for ident in sorted(index):
                meta = index[ident]
                lock = FileLock(f"file:{ident}", self.timeout)
                if not lock.acquire(blocking_wait=2.0):
                    report.append({
                        "identifier": ident,
                        "file_name": meta["file_name"],
                        "owner": meta["owner"],
                        "status": "BUSY",
                        "replicas": {},
                    })
                    continue
                try:
                    statuses, fixed = self.store.repair(meta["owner"], ident, meta.get("checksum"))
                finally:
                    lock.release()
                report.append(self._integrity_row(ident, meta, statuses, fixed))
            return report

        return self._run(session, "INTEGRITY_CHECK", "all", do)

    @staticmethod
    def _integrity_row(ident, meta, statuses, fixed):
        good = [s for s, st in statuses.items() if st in ("OK", "RECOVERED")]
        if not good:
            status = "LOST"
        elif len(good) < len(statuses):
            status = "DEGRADED"
        elif fixed:
            status = "RECOVERED"
        else:
            status = "CONSISTENT"
        return {
            "identifier": ident,
            "file_name": meta["file_name"],
            "owner": meta["owner"],
            "status": status,
            "replicas": statuses,
        }

    # ------------------------------------------------------------------
    # System operations
    # ------------------------------------------------------------------
    def status(self):
        index = self._load_index()
        clients = [{
            "username": s.get("username"),
            "client_id": s.get("client_id"),
            "pid": s.get("pid"),
        } for s in self.sessions.active()]
        servers = []
        for name in self.servers:
            healthy = self.store.is_healthy(name)
            servers.append({
                "name": name,
                "healthy": healthy,
                "files": self.store.count_files(name) if healthy else 0,
                "bytes": self.store.disk_usage(name) if healthy else 0,
            })
        distribution = {}
        for ident in sorted(index):
            meta = index[ident]
            distribution[ident] = self.store.presence(meta["owner"], ident)
        return {
            "active_clients": clients,
            "max_clients": self.sessions.max_clients,
            "storage_servers": servers,
            "file_distribution": distribution,
            "total_files": len(index),
            "total_bytes": sum(s["bytes"] for s in servers),
        }

    def get_config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_layout()
        ensure_config()
        for name in self.servers:
            os.makedirs(server_dir(name), exist_ok=True)
        log_operation(None, "INIT_SYSTEM", "system", "SUCCESS")
        return "System initialized."

    def cleanup(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_layout()
        log_operation(None, "CLEANUP", "system", "SUCCESS", "user data deleted")
        return "System cleaned up."
