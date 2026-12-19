"""Proxy server: validates sessions, enforces permissions and coordinates storage."""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs.config import (
    ensure_default_config,
    load_system_config,
    load_users,
    read_json,
    write_json,
)
from distributed_fs.errors import DFSError, FileBusyError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import operation_logger
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    METADATA_FILE,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_layout,
)
from distributed_fs.permissions import LEVELS, is_allowed, verify_permission
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager

META_LOCK = "meta"
MAX_NAME_LENGTH = 100
INVALID_NAME_CHARS = set('/\\:*?"<>|')


def make_file_id(owner, file_name):
    """File identifiers use the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def validate_file_name(file_name):
    if (not file_name or len(file_name) > MAX_NAME_LENGTH or file_name in (".", "..")
            or any(ch in INVALID_NAME_CHARS for ch in file_name)
            or any(ord(ch) < 32 for ch in file_name)):
        raise DFSError("Invalid file name.")


class Proxy:
    """Single entry point for all client requests."""

    def __init__(self):
        ensure_layout()
        ensure_default_config()
        self.system_config = load_system_config()
        self.users = load_users()
        self.operation_timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionManager(self.system_config["max_clients"], self.operation_timeout)
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.log = operation_logger

    # ----- metadata helpers -------------------------------------------------

    def _load_meta(self):
        data = read_json(METADATA_FILE, {})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def _save_meta(self, files):
        write_json(METADATA_FILE, {"files": files})

    def _load_perms(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_perms(self, perms):
        write_json(PERMISSIONS_FILE, perms)

    def _meta_lock(self):
        return FileLock(META_LOCK, self.operation_timeout)

    @contextmanager
    def _file_write_lock(self, file_id):
        """Exclusive write lock for one file; never waits for another writer."""
        lock = FileLock(f"file_{file_id}", self.operation_timeout)
        if not lock.acquire(0):
            raise FileBusyError(
                "File is being written by another process, please retry later.")
        try:
            yield
        finally:
            lock.release()

    @contextmanager
    def _queued(self, session, operation, target):
        """Record a mutating operation in a queue file under temp/."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        client_id = session.get("client_id", "unknown")
        record = {
            "client_id": client_id,
            "username": session.get("username"),
            "operation": operation,
            "target": target,
            "request_time": time.time(),
            "status": "pending",
        }
        path = os.path.join(TEMP_DIR, f"queue_{time.time_ns()}_{client_id}.json")
        write_json(path, record)
        try:
            yield record
        except BaseException:
            record["status"] = "failed"
            write_json(path, record)
            raise
        record["status"] = "completed"
        write_json(path, record)

    def _session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise DFSError("Not logged in. Please use the login command.")
        return session

    def _resolve(self, user, file_name):
        """Own file first, otherwise another user's file with the same name."""
        files = self._load_meta()
        own_id = make_file_id(user, file_name)
        if own_id in files:
            return own_id, files[own_id]
        for file_id, meta in sorted(files.items()):
            if meta.get("name") == file_name:
                return file_id, meta
        raise DFSError("File not found.")

    def _check(self, user, owner, file_id, operation):
        level = self._load_perms().get(file_id, "private")
        if not verify_permission(user, owner, file_id, level, operation):
            raise DFSError("Permission denied.")

    # ----- authentication ---------------------------------------------------

    def login(self, username, password, client_id):
        user = self.users.get(username)
        try:
            if user is None:
                raise DFSError("User does not exist.")
            if user.get("password") != password:
                raise DFSError("Incorrect password.")
            session_id = self.sessions.login(username, client_id)
        except DFSError as exc:
            self.log.log(username, "LOGIN_FAILURE", None, "FAILED", str(exc))
            raise
        self.log.log(username, "LOGIN_SUCCESS", None, "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.logout(session_id)
        self.log.log(session["username"], "LOGOUT", None, "SUCCESS",
                     f"client={session.get('client_id')}")

    # ----- file operations --------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if permission not in LEVELS:
            raise DFSError("Invalid permission. Choose one of: full, writable, readonly, private.")
        file_id = make_file_id(user, file_name)
        with self._queued(session, "CREATE_FILE", file_name):
            with self._file_write_lock(file_id):
                with self._meta_lock():
                    files = self._load_meta()
                    if file_id in files:
                        raise DFSError("File already exists.")
                    replicas = self.storage.write_replicas(user, file_id, b"")
                    files[file_id] = {
                        "name": file_name,
                        "owner": user,
                        "created": time.time(),
                        "modified": time.time(),
                        "size": 0,
                        "replicas": replicas,
                    }
                    self._save_meta(files)
                    perms = self._load_perms()
                    perms[file_id] = permission
                    self._save_perms(perms)
        self.log.log(user, "CREATE_FILE", file_name, "SUCCESS",
                     f"file_id={file_id}, permission={permission}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id, meta = self._resolve(user, file_name)
        self._check(user, meta["owner"], file_id, "read")
        data = self.storage.read_content(meta["owner"], file_id)
        self.log.log(user, "READ_FILE", file_name, "SUCCESS", f"file_id={file_id}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        file_id, meta = self._resolve(user, file_name)
        data = str(content).encode("utf-8")
        if len(data) > self.max_file_size:
            raise DFSError("File exceeds the size limit of 500KB.")
        self._check(user, meta["owner"], file_id, "write")
        with self._queued(session, "WRITE_FILE", file_name):
            with self._file_write_lock(file_id):
                replicas = self.storage.write_replicas(meta["owner"], file_id, data)
                with self._meta_lock():
                    files = self._load_meta()
                    if file_id in files:
                        files[file_id]["size"] = len(data)
                        files[file_id]["modified"] = time.time()
                        files[file_id]["replicas"] = replicas
                        self._save_meta(files)
        self.log.log(user, "WRITE_FILE", file_name, "SUCCESS",
                     f"file_id={file_id}, size={len(data)}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id, meta = self._resolve(user, file_name)
        self._check(user, meta["owner"], file_id, "delete")
        with self._queued(session, "DELETE_FILE", file_name):
            with self._file_write_lock(file_id):
                self.storage.delete_replicas(meta["owner"], file_id)
                with self._meta_lock():
                    files = self._load_meta()
                    files.pop(file_id, None)
                    self._save_meta(files)
                    perms = self._load_perms()
                    perms.pop(file_id, None)
                    self._save_perms(perms)
        self.log.log(user, "DELETE_FILE", file_name, "SUCCESS", f"file_id={file_id}")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = str(keyword).lower()
        files = self._load_meta()
        perms = self._load_perms()
        located = self.storage.scan()
        results = []
        for file_id in sorted(located):
            meta = files.get(file_id)
            if meta is None or needle not in str(meta.get("name", "")).lower():
                continue
            level = perms.get(file_id, "private")
            if not is_allowed(user, meta["owner"], level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "name": meta["name"],
                "owner": meta["owner"],
                "permission": level,
                "servers": list(located[file_id]["servers"]),
            })
        self.log.log(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        if target not in self.users:
            raise DFSError(f"Unknown user: {target}.")
        files = self._load_meta()
        perms = self._load_perms()
        rows = []
        for file_id in sorted(files):
            meta = files[file_id]
            if meta.get("owner") != target:
                continue
            level = perms.get(file_id, "private")
            if not is_allowed(user, target, level, "read"):
                continue
            rows.append({
                "file_id": file_id,
                "name": meta.get("name", file_id),
                "owner": target,
                "permission": level,
                "size": int(meta.get("size", 0)),
                "replicas": self.storage.replica_states(target, file_id),
            })
        self.log.log(user, "LIST_FILES", target, "SUCCESS", f"files={len(rows)}")
        return rows

    # ----- integrity, status and system management --------------------------

    def integrity(self, session_id):
        session = self._session(session_id)
        files = self._load_meta()
        results = []
        for file_id in sorted(files):
            meta = files[file_id]
            try:
                with self._file_write_lock(file_id):
                    result = self.storage.check_and_repair(
                        meta["owner"], file_id, int(meta.get("size", 0)))
            except FileBusyError:
                result = {"file": file_id, "owner": meta.get("owner"), "states": {},
                          "recovered": [], "status": "BUSY", "size_ok": None,
                          "elapsed_ms": 0.0}
            results.append(result)
        self.log.log(session["username"], "INTEGRITY_CHECK", None, "SUCCESS",
                     f"files={len(results)}")
        return results

    def status(self):
        servers = {name: ("online" if self.storage.server_available(name) else "offline")
                   for name in self.storage.server_names}
        return {
            "active_clients": self.sessions.active(),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "distribution": self.storage.distribution(),
            "file_count": len(self._load_meta()),
        }

    def config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_layout()
        ensure_default_config()
        self.log.log("system", "INIT", None, "SUCCESS")
        return "System initialized."

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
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
        ensure_layout()
        self.log.log("system", "CLEANUP", None, "SUCCESS",
                     "servers, clients and logs cleared")
        return "System cleaned up."
