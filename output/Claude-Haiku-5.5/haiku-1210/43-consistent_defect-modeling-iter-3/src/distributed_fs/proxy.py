"""Proxy server: sessions, permission checks, file operations and replication."""

import os
import re
import shutil
import uuid
from datetime import datetime

from distributed_fs.access_control import (
    DEFAULT_PERMISSION,
    is_operation_allowed,
    normalize_permission,
)
from distributed_fs.config_store import (
    ensure_default_config,
    load_system_config,
    load_users,
)
from distributed_fs.file_lock import FileLock
from distributed_fs.json_store import LockedJsonFile
from distributed_fs.operation_log import log_operation
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.paths import (
    CLIENTS_DIR,
    FILE_INDEX_FILE,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_directories,
)
from distributed_fs.session_manager import SessionManager
from distributed_fs.storage import STATE_OK, StorageCluster, sha256_hex

_FILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class FileSystemError(Exception):
    """User-facing error raised by proxy operations."""


def make_file_id(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def is_valid_file_name(file_name):
    return bool(file_name) and _FILE_NAME_RE.match(file_name) is not None and ".." not in file_name


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _clear_directory(path):
    if not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                os.remove(full)
        except OSError:
            pass


class Proxy:
    """Coordinates clients with storage servers. One instance per client process."""

    def __init__(self):
        ensure_default_config()
        self.system_config = load_system_config()
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size_bytes"])
        server_names = list(self.system_config["storage_servers"])
        ensure_directories(server_names)
        self.storage = StorageCluster(server_names, self.system_config["replication_factor"])
        self.sessions = SessionManager(self.system_config["max_clients"], self.operation_timeout)
        self._index = LockedJsonFile(
            FILE_INDEX_FILE, os.path.join(TEMP_DIR, "file_index.lock"), self.operation_timeout, 5.0
        )
        self._permissions = LockedJsonFile(
            PERMISSIONS_FILE, os.path.join(TEMP_DIR, "permissions.lock"), self.operation_timeout, 5.0
        )

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FileSystemError("Please login first.")
        return session

    def _files(self):
        return self._index.read({"files": {}}).get("files", {})

    def _permission_of(self, file_id):
        perms = self._permissions.read({"permissions": {}}).get("permissions", {})
        return perms.get(file_id, DEFAULT_PERMISSION)

    def _set_permission(self, file_id, level):
        def mutate(data):
            data.setdefault("permissions", {})[file_id] = level

        self._permissions.update(mutate, {"permissions": {}})

    def _drop_permission(self, file_id):
        def mutate(data):
            data.setdefault("permissions", {}).pop(file_id, None)

        self._permissions.update(mutate, {"permissions": {}})

    def _resolve(self, username, file_name):
        """Prefer the current user's file of that name, else another user's file."""
        files = self._files()
        own_id = make_file_id(username, file_name)
        if own_id in files:
            return files[own_id]
        for file_id in sorted(files):
            if files[file_id].get("file_name") == file_name:
                return files[file_id]
        return None

    def _check(self, username, operation, file_name, owner, level):
        """Verify permission before an operation and record the verification."""
        allowed = is_operation_allowed(level, username == owner, operation)
        result = "GRANTED" if allowed else "DENIED"
        log_operation(username, f"PERMISSION_CHECK:{operation.upper()}", file_name, level, result)
        if not allowed:
            raise FileSystemError("Permission denied.")

    def _acquire_file_lock(self, file_id):
        lock = FileLock(
            os.path.join(TEMP_DIR, f"{file_id}.lock"),
            stale_seconds=self.operation_timeout,
            wait_seconds=0.0,
        )
        if not lock.acquire():
            raise FileSystemError("File is being written by another process. Please retry later.")
        return lock

    def _run_locked(self, session, file_id, operation, func):
        """Queue the request, hold the per-file lock while running func, and record status."""
        queue = OperationQueue(file_id, self.operation_timeout)
        entry_id = queue.enqueue(session["client_id"], operation)
        try:
            lock = self._acquire_file_lock(file_id)
        except FileSystemError:
            queue.set_status(entry_id, "rejected")
            raise
        try:
            result = func()
        except Exception:
            queue.set_status(entry_id, "failed")
            raise
        finally:
            lock.release()
        queue.set_status(entry_id, "completed")
        return result

    def _read_with_recovery(self, meta):
        owner = meta["owner"]
        file_id = meta["file_id"]
        checksum = meta["checksum"]
        states = self.storage.replica_states(owner, file_id, checksum)
        if any(state != STATE_OK for state in states.values()):
            recovered = self.storage.recover(owner, file_id, checksum)
            if recovered:
                log_operation("system", "RECOVER_REPLICA", file_id, "-",
                              "RECOVERED:" + ",".join(recovered))
        return self.storage.read_valid(owner, file_id, checksum)

    # --------------------------------------------------------- session control

    def login(self, username, password):
        """Authenticate and open a session. Returns (session_id or None, message)."""
        users = load_users()
        if username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "-", "UNKNOWN_USER")
            return None, "Login failed: unknown username."
        if users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "-", "WRONG_PASSWORD")
            return None, "Login failed: incorrect password."
        session_id = uuid.uuid4().hex
        pid = os.getpid()
        if not self.sessions.register(session_id, f"client_{pid}", username, pid):
            log_operation(username, "LOGIN_FAILED", "-", "-", "MAX_CLIENTS")
            return None, "Maximum number of clients reached."
        log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id, "Login successful."

    def logout(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            return False
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "-", "SUCCESS")
        return True

    def session_username(self, session_id):
        return self._session(session_id)["username"]

    # ------------------------------------------------------------ file access

    def create_file(self, session_id, file_name, permission=DEFAULT_PERMISSION):
        session = self._session(session_id)
        username = session["username"]
        if not is_valid_file_name(file_name):
            raise FileSystemError(
                "Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters)."
            )
        level = normalize_permission(permission)
        if level is None:
            raise FileSystemError("Invalid permission. Use writable, readonly, or private.")
        file_id = make_file_id(username, file_name)
        self._check(username, "create", file_name, username, level)

        def do_create():
            if file_id in self._files():
                raise FileSystemError("File already exists.")
            replicas = self.storage.write_replicas(username, file_id, b"")
            if not replicas:
                raise FileSystemError("No storage server is available.")
            meta = {
                "file_id": file_id,
                "file_name": file_name,
                "owner": username,
                "created_at": _now_iso(),
                "modified_at": _now_iso(),
                "size": 0,
                "checksum": sha256_hex(b""),
                "replicas": replicas,
            }

            def add(data):
                data.setdefault("files", {})[file_id] = meta

            self._index.update(add, {"files": {}})
            self._set_permission(file_id, level)
            log_operation(username, "CREATE_FILE", file_name, level, "SUCCESS")
            return "File created successfully."

        return self._run_locked(session, file_id, "CREATE_FILE", do_create)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        meta = self._resolve(username, file_name)
        if meta is None:
            raise FileSystemError("File not found.")
        level = self._permission_of(meta["file_id"])
        self._check(username, "read", file_name, meta["owner"], level)
        data = self._read_with_recovery(meta)
        if data is None:
            raise FileSystemError("No valid replica is available for this file.")
        log_operation(username, "READ_FILE", file_name, level, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        meta = self._resolve(username, file_name)
        if meta is None:
            raise FileSystemError("File not found.")
        file_id = meta["file_id"]
        owner = meta["owner"]
        level = self._permission_of(file_id)
        self._check(username, "write", file_name, owner, level)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FileSystemError("File exceeds the 500KB size limit.")

        def do_write():
            replicas = self.storage.write_replicas(owner, file_id, data)
            if not replicas:
                raise FileSystemError("No storage server is available.")
            checksum = sha256_hex(data)

            def mutate(d):
                entry = d.setdefault("files", {}).get(file_id)
                if entry is None:
                    raise FileSystemError("File not found.")
                entry.update(size=len(data), checksum=checksum,
                             replicas=replicas, modified_at=_now_iso())

            self._index.update(mutate, {"files": {}})
            log_operation(username, "WRITE_FILE", file_name, level, "SUCCESS")
            return "File written successfully."

        return self._run_locked(session, file_id, "WRITE_FILE", do_write)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        meta = self._resolve(username, file_name)
        if meta is None:
            raise FileSystemError("File not found.")
        file_id = meta["file_id"]
        owner = meta["owner"]
        level = self._permission_of(file_id)
        self._check(username, "delete", file_name, owner, level)

        def do_delete():
            self.storage.remove_replicas(owner, file_id)

            def drop(data):
                data.setdefault("files", {}).pop(file_id, None)

            self._index.update(drop, {"files": {}})
            self._drop_permission(file_id)
            log_operation(username, "DELETE_FILE", file_name, level, "SUCCESS")
            return "File deleted successfully."

        return self._run_locked(session, file_id, "DELETE_FILE", do_delete)

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        username = session["username"]
        needle = keyword.lower()
        results = []
        for file_id, meta in sorted(self._files().items()):
            if needle in meta["file_name"].lower():
                locations = [
                    s for s in self.storage.server_names
                    if self.storage.replica_exists(s, meta["owner"], file_id)
                ]
                results.append({
                    "file_name": meta["file_name"],
                    "owner": meta["owner"],
                    "locations": locations,
                })
        log_operation(username, "SEARCH_FILE", keyword, "-", f"{len(results)} matches")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        username = session["username"]
        target = owner or username
        if target not in load_users():
            raise FileSystemError(f"Unknown user: {target}.")
        results = []
        for file_id, meta in sorted(self._files().items()):
            if meta["owner"] != target:
                continue
            level = self._permission_of(file_id)
            if target != username and not is_operation_allowed(level, False, "read"):
                continue
            distribution = self.storage.replica_states(meta["owner"], file_id, meta["checksum"])
            results.append({
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": level,
                "size": meta.get("size", 0),
                "distribution": distribution,
            })
        log_operation(username, "LIST_FILES", target, "-", f"{len(results)} files")
        return results

    # ------------------------------------------------------ system operations

    def integrity_check(self):
        """Verify existence and content of every replica; recover where possible."""
        results = []
        for file_id, meta in sorted(self._files().items()):
            owner = meta["owner"]
            checksum = meta["checksum"]
            before = self.storage.replica_states(owner, file_id, checksum)
            recovered = []
            if any(state != STATE_OK for state in before.values()):
                recovered = self.storage.recover(owner, file_id, checksum)
            after = self.storage.replica_states(owner, file_id, checksum)
            consistent = all(state == STATE_OK for state in after.values())
            results.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": owner,
                "replicas": after,
                "recovered": recovered,
                "consistent": consistent,
            })
            log_operation("system", "INTEGRITY_CHECK", file_id, "-",
                          "CONSISTENT" if consistent else "INCONSISTENT")
        return results

    def system_status(self):
        active = self.sessions.list_active()
        files = self._files()
        names = self.storage.server_names
        distribution = {s: 0 for s in names}
        for file_id, meta in files.items():
            for server in names:
                if self.storage.replica_exists(server, meta["owner"], file_id):
                    distribution[server] += 1
        return {
            "active_sessions": len(active),
            "max_clients": int(self.system_config["max_clients"]),
            "active_users": sorted({s["username"] for s in active}),
            "servers": self.storage.health_status(),
            "distribution": distribution,
            "file_count": len(files),
        }

    def get_config(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_capacity": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.operation_timeout),
        }

    def init_system(self):
        ensure_default_config()
        ensure_directories(list(self.system_config["storage_servers"]))
        return "System initialized."

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) while keeping config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_directories(list(self.system_config["storage_servers"]))
        return "System cleaned up."
