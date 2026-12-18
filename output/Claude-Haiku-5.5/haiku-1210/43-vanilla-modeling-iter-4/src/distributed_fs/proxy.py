"""Proxy server: session handling, access control, replication and recovery."""
import os
import re
import shutil
import time
from contextlib import contextmanager

from .config import ensure_directories, ensure_default_configs, load_system_config, load_users
from .constants import (
    BUSY_MESSAGE,
    CLIENTS_DIR,
    LOGS_DIR,
    NOT_LOGGED_IN_MESSAGE,
    PERMISSION_LEVELS,
    SERVERS_DIR,
)
from .errors import FSError
from .filelock import FileLock
from .logger import log_operation
from .metadata import MetadataIndex
from .opqueue import enqueue, update as update_queue
from .permissions import enforce, is_allowed
from .sessions import SessionStore
from .storage import StorageCluster, checksum


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    """The proxy server. Every file operation goes through this class."""

    def __init__(self):
        ensure_directories()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.client_id = f"client_{os.getpid()}"
        self.sessions = SessionStore(self.system_config["max_clients"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.index = MetadataIndex()
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_file_bytes = int(self.system_config["max_file_bytes"])

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise FSError(NOT_LOGGED_IN_MESSAGE)
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError(NOT_LOGGED_IN_MESSAGE)
        return session

    def _username(self, session_id):
        return self._session(session_id)["username"]

    @staticmethod
    def _validate_name(name):
        if (not name or len(name) > 128 or name in (".", "..")
                or not re.fullmatch(r"[A-Za-z0-9._-]+", name)):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 characters).")

    def _resolve(self, username, file_name):
        """Resolve a file name to (file_id, metadata, permission level).

        The current user's own file is preferred; otherwise another user's
        file with the same name is used.
        """
        meta, perms = self.index.read()
        files = meta["files"]
        own_id = f"{username}_{file_name}"
        if own_id in files:
            file_id = own_id
        else:
            matches = sorted(fid for fid, entry in files.items() if entry.get("file_name") == file_name)
            if not matches:
                raise FSError("File not found.")
            file_id = matches[0]
        return file_id, files[file_id], perms.get(file_id, "private")

    def _exclusive(self, file_id):
        lock = FileLock(f"file_{file_id}", timeout=self.timeout)
        if not lock.acquire(blocking=False):
            raise FSError(BUSY_MESSAGE)
        return lock

    def _shared(self, file_id):
        lock = FileLock(f"file_{file_id}", timeout=self.timeout, shared=True)
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        return lock

    def _inspect_locked(self, file_id, entry):
        lock = self._shared(file_id)
        try:
            return self.storage.inspect(entry["owner"], file_id, entry["replicas"], entry["checksum"])
        finally:
            lock.release()

    def _repair(self, file_id):
        """Restore missing or corrupt replicas from a valid copy."""
        lock = FileLock(f"file_{file_id}", timeout=self.timeout)
        if not lock.acquire(blocking=False):
            return []
        try:
            meta, _ = self.index.read()
            entry = meta["files"].get(file_id)
            if entry is None:
                return []
            statuses, good = self.storage.inspect(
                entry["owner"], file_id, entry["replicas"], entry["checksum"])
            if good is None:
                return []
            repaired = []
            for server, status in statuses.items():
                if status in ("MISSING", "CORRUPT") and self.storage.write_replica(
                        server, entry["owner"], file_id, good):
                    repaired.append(server)
            if repaired:
                log_operation(entry["owner"], "REPAIR_REPLICA", file_id, "SUCCESS",
                              "restored on " + ", ".join(repaired))
            return repaired
        finally:
            lock.release()

    @contextmanager
    def _queued(self, file_id, operation):
        entry_id = enqueue(file_id, self.client_id, operation)
        try:
            yield
        except BaseException:
            update_queue(file_id, entry_id, "failed")
            raise
        update_queue(file_id, entry_id, "completed")

    @staticmethod
    def _audit(username, operation, target, action):
        try:
            result = action()
        except FSError as exc:
            log_operation(username, operation, target, "FAILED", str(exc))
            raise
        log_operation(username, operation, target, "SUCCESS")
        return result

    def _describe(self, file_id, entry, level):
        statuses, _ = self._inspect_locked(file_id, entry)
        return {
            "file_name": entry["file_name"],
            "owner": entry["owner"],
            "permission": level,
            "size": entry.get("size", 0),
            "replicas": statuses,
        }

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def login(self, username, password):
        users = load_users()
        if username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "user not found")
            raise FSError("User not found.")
        user_entry = users[username]
        expected = user_entry.get("password") if isinstance(user_entry, dict) else None
        if expected != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
            raise FSError("Incorrect password.")
        try:
            session_id = self.sessions.create(username, self.client_id, os.getpid())
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        username = self._username(session_id)
        permission = (permission or "").lower()

        def action():
            self._validate_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            file_id = f"{username}_{file_name}"
            lock = self._exclusive(file_id)
            try:
                with self._queued(file_id, "CREATE_FILE"):
                    def txn(meta, perms):
                        if file_id in meta["files"]:
                            raise FSError("File already exists.")
                        written = self.storage.write_all(username, file_id, "")
                        if not written:
                            raise FSError("No storage server is available.")
                        now = _now()
                        meta["files"][file_id] = {
                            "file_name": file_name,
                            "owner": username,
                            "created": now,
                            "modified": now,
                            "size": 0,
                            "checksum": checksum(""),
                            "replicas": list(self.storage.server_names),
                        }
                        perms[file_id] = permission
                    self.index.transaction(txn)
            finally:
                lock.release()

        return self._audit(username, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        username = self._username(session_id)

        def action():
            file_id, entry, level = self._resolve(username, file_name)
            enforce(username, "read", file_id, entry["owner"], level)
            with self._queued(file_id, "READ_FILE"):
                statuses, content = self._inspect_locked(file_id, entry)
            if content is None:
                raise FSError("File content is unavailable: no valid replica found.")
            if any(status != "OK" for status in statuses.values()):
                self._repair(file_id)
            return content

        return self._audit(username, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        username = self._username(session_id)
        size = len(content.encode("utf-8"))

        def action():
            file_id, entry, level = self._resolve(username, file_name)
            enforce(username, "write", file_id, entry["owner"], level)
            if size > self.max_file_bytes:
                raise FSError("File exceeds the maximum size of 500KB.")
            lock = self._exclusive(file_id)
            try:
                with self._queued(file_id, "WRITE_FILE"):
                    def txn(meta, perms):
                        current = meta["files"].get(file_id)
                        if current is None:
                            raise FSError("File not found.")
                        written = self.storage.write_all(entry["owner"], file_id, content)
                        if not written:
                            raise FSError("No storage server is available.")
                        current["checksum"] = checksum(content)
                        current["size"] = size
                        current["modified"] = _now()
                    self.index.transaction(txn)
            finally:
                lock.release()

        return self._audit(username, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        username = self._username(session_id)

        def action():
            file_id, entry, level = self._resolve(username, file_name)
            enforce(username, "delete", file_id, entry["owner"], level)
            lock = self._exclusive(file_id)
            try:
                with self._queued(file_id, "DELETE_FILE"):
                    def txn(meta, perms):
                        for server in entry["replicas"]:
                            self.storage.delete_replica(server, entry["owner"], file_id)
                        meta["files"].pop(file_id, None)
                        perms.pop(file_id, None)
                    self.index.transaction(txn)
            finally:
                lock.release()

        return self._audit(username, "DELETE_FILE", file_name, action)

    def search(self, session_id, keyword):
        username = self._username(session_id)
        meta, perms = self.index.read()
        needle = keyword.lower()
        results = []
        for file_id in sorted(meta["files"]):
            entry = meta["files"][file_id]
            if needle not in entry["file_name"].lower():
                continue
            level = perms.get(file_id, "private")
            if not is_allowed(username, entry["owner"], level, "read"):
                continue
            results.append(self._describe(file_id, entry, level))
        log_operation(username, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def ls(self, session_id, owner=None):
        username = self._username(session_id)
        owner = owner or username
        meta, perms = self.index.read()
        rows = []
        for file_id in sorted(meta["files"]):
            entry = meta["files"][file_id]
            if entry["owner"] != owner:
                continue
            level = perms.get(file_id, "private")
            if not is_allowed(username, owner, level, "read"):
                continue
            rows.append(self._describe(file_id, entry, level))
        log_operation(username, "LIST_FILES", owner, "SUCCESS", f"count={len(rows)}")
        return rows

    def integrity(self, session_id):
        username = self._username(session_id)
        meta, _ = self.index.read()
        report = []
        for file_id in sorted(meta["files"]):
            entry = meta["files"][file_id]
            statuses, _ = self._inspect_locked(file_id, entry)
            consistent = all(status == "OK" for status in statuses.values())
            repaired = [] if consistent else self._repair(file_id)
            report.append({
                "file_name": entry["file_name"],
                "owner": entry["owner"],
                "statuses": statuses,
                "consistent": consistent,
                "repaired": repaired,
            })
        log_operation(username, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}")
        return report

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def status(self):
        meta, _ = self.index.read()
        distribution = {server: 0 for server in self.storage.server_names}
        for file_id, entry in meta["files"].items():
            for server in self.storage.server_names:
                if os.path.isfile(self.storage.replica_path(server, entry["owner"], file_id)):
                    distribution[server] += 1
        return {
            "active_sessions": len(self.sessions.list_active()),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.health_report(),
            "distribution": distribution,
            "file_count": len(meta["files"]),
        }

    def config(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "max_clients": self.sessions.max_clients,
            "cache_capacity": int(self.system_config["cache_size"]),
            "operation_timeout": self.timeout,
        }

    def cleanup(self):
        """Delete user data: contents of servers/, clients/ and logs/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_directories()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "servers, clients and logs cleared")
