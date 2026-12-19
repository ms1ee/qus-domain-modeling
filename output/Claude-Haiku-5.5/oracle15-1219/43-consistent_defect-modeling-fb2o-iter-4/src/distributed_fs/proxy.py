"""Proxy server: authentication, permission enforcement, concurrency control,
replication and metadata handling for every file operation.

A session_id that is not registered is treated as an anonymous requester; the
CLI front end enforces login before it reaches the proxy.
"""

import os
import re
import shutil
from datetime import datetime

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    MAX_FILE_BYTES,
    SERVERS_DIR,
    STORAGE_SERVER_IDS,
    TEMP_DIR,
    client_id_for_pid,
    ensure_directories,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_event
from distributed_fs.metadata import MetadataStore
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.permissions import (
    ACTION_DELETE,
    ACTION_READ,
    ACTION_WRITE,
    is_allowed,
    normalize_permission,
    verify,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import OK, StorageCluster, checksum, consistency_of

NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
SYSTEM_USER = "system"
ANONYMOUS = "anonymous"
BUSY_MESSAGE = "File is being written by another process. Please retry later."


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _validate_name(file_name):
    if not file_name or not NAME_PATTERN.fullmatch(file_name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")


class Proxy:
    def __init__(self):
        ensure_directories()
        self.system_config = load_system_config()
        self.max_file_bytes = int(self.system_config.get("max_file_bytes", MAX_FILE_BYTES))
        self.timeout = int(self.system_config.get("operation_timeout_seconds", 60))
        self.storage = StorageCluster(tuple(self.system_config.get("storage_servers", STORAGE_SERVER_IDS)))
        self.sessions = SessionManager(int(self.system_config.get("max_clients", 3)))
        self.metadata = MetadataStore()

    # ------------------------------------------------------------------ helpers
    def _session_user(self, session_id):
        """Return the username bound to a session, or None for anonymous requests."""
        if not session_id:
            return None
        session = self.sessions.get(session_id)
        return session["username"] if session else None

    def _lock_for(self, file_name):
        """Write lock identified by the resource (file) name: temp/<filename>.lock."""
        return FileLock(os.path.join(TEMP_DIR, f"{file_name}.lock"), owner=str(os.getpid()), timeout=self.timeout)

    def _scan_disk(self, file_name):
        """Find replicas named <owner>_<file_name> on the storage servers.
        Returns a list of (owner, file_id) pairs."""
        found = []
        for server in self.storage.servers:
            if not os.path.isdir(server.path):
                continue
            for owner in sorted(os.listdir(server.path)):
                owner_dir = os.path.join(server.path, owner)
                if not os.path.isdir(owner_dir):
                    continue
                file_id = f"{owner}_{file_name}"
                if os.path.isfile(os.path.join(owner_dir, file_id)) and (owner, file_id) not in found:
                    found.append((owner, file_id))
        return found

    def _adopt(self, owner, file_name, file_id):
        """Register a replica found on disk but missing from the index."""
        data = None
        for server in self.storage.servers:
            path = server.replica_path(owner, file_id)
            if server.is_healthy() and os.path.isfile(path):
                try:
                    with open(path, "rb") as handle:
                        data = handle.read()
                    break
                except OSError:
                    continue
        if data is None:
            raise FSError("File not found.")
        digest = checksum(data)
        now = _now()

        def apply(files):
            record = files.get(file_id)
            if record is None:
                record = {
                    "file_id": file_id,
                    "file_name": file_name,
                    "owner": owner,
                    "permission": "writable",
                    "created_at": now,
                    "modified_at": now,
                    "size": len(data),
                    "checksum": digest,
                }
                files[file_id] = record
            return record

        return self.metadata.update(apply)

    def _resolve(self, user, file_name):
        """Find the user's own file first, otherwise another user's file of that name."""
        files = self.metadata.load()
        if user is not None:
            own = files.get(f"{user}_{file_name}")
            if own is not None:
                return own
        matches = sorted(
            (entry for entry in files.values() if entry.get("file_name") == file_name),
            key=lambda entry: entry["file_id"],
        )
        if matches:
            return matches[0]
        candidates = self._scan_disk(file_name)
        if candidates:
            preferred = user or ANONYMOUS
            candidates.sort(key=lambda c: (c[0] != preferred, c[1]))
            owner, file_id = candidates[0]
            return self._adopt(owner, file_name, file_id)
        raise FSError("File not found.")

    # ----------------------------------------------------------- session ops
    def login(self, username, password):
        users = load_users()
        if username not in users or users[username] != password:
            log_event(username, "LOGIN_FAILED", None, None, "FAILED", "invalid credentials")
            raise FSError("Login failed: invalid username or password.")
        try:
            session_id = self.sessions.create(username, os.getpid())
        except FSError as err:
            log_event(username, "LOGIN_FAILED", None, None, "FAILED", err.message)
            raise
        log_event(username, "LOGIN_SUCCESS", None, None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            return
        self.sessions.remove(session_id)
        log_event(session["username"], "LOGOUT", None, None, "SUCCESS")

    # ------------------------------------------------------------ file ops
    def create_file(self, session_id, file_name, permission="writable"):
        user = self._session_user(session_id)
        _validate_name(file_name)
        level = normalize_permission(permission)
        owner_name = user or ANONYMOUS
        file_id = f"{owner_name}_{file_name}"
        entry_id, blocked = OperationQueue.enqueue(file_name, client_id_for_pid(os.getpid()), "CREATE_FILE")
        lock = self._lock_for(file_name)
        try:
            if blocked:
                raise FSError(BUSY_MESSAGE)
            if not lock.acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                if file_id in self.metadata.load():
                    raise FSError("File already exists.")
                data = b""
                self.storage.write_replicas(owner_name, file_id, data)
                now = _now()

                def apply(files):
                    if file_id in files:
                        raise FSError("File already exists.")
                    files[file_id] = {
                        "file_id": file_id,
                        "file_name": file_name,
                        "owner": owner_name,
                        "permission": level,
                        "created_at": now,
                        "modified_at": now,
                        "size": 0,
                        "checksum": checksum(data),
                    }

                self.metadata.update(apply)
            finally:
                lock.release()
        except FSError as err:
            OperationQueue.mark(file_name, entry_id, "failed")
            log_event(user, "CREATE_FILE", file_name, level, "FAILED", err.message)
            raise
        OperationQueue.mark(file_name, entry_id, "completed")
        log_event(user, "CREATE_FILE", file_name, level, "SUCCESS")

    def read_file(self, session_id, file_name):
        # Reads take no exclusive lock, so any number of processes may read at once.
        user = self._session_user(session_id)
        _validate_name(file_name)
        entry_id, _ = OperationQueue.enqueue(
            file_name, client_id_for_pid(os.getpid()), "READ_FILE", exclusive=False
        )
        try:
            entry = self._resolve(user, file_name)
            owner, file_id, level = entry["owner"], entry["file_id"], entry["permission"]
            verify(user, ACTION_READ, owner, file_name, level)
            data, recovered = self.storage.read_with_recovery(owner, file_id, entry["checksum"])
        except FSError as err:
            OperationQueue.mark(file_name, entry_id, "failed")
            log_event(user, "READ_FILE", file_name, None, "FAILED", err.message)
            raise
        OperationQueue.mark(file_name, entry_id, "completed")
        for server_id in recovered:
            log_event(SYSTEM_USER, "RECOVERY", file_name, level, "RESTORED", f"replica={server_id}")
        log_event(user, "READ_FILE", file_name, level, "SUCCESS", "source=storage")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        user = self._session_user(session_id)
        _validate_name(file_name)
        entry = self._resolve(user, file_name)
        owner, file_id, level = entry["owner"], entry["file_id"], entry["permission"]
        entry_id, blocked = OperationQueue.enqueue(file_name, client_id_for_pid(os.getpid()), "WRITE_FILE")
        lock = self._lock_for(file_name)
        try:
            verify(user, ACTION_WRITE, owner, file_name, level)
            data = content.encode("utf-8")
            if len(data) > self.max_file_bytes:
                raise FSError("File too large. Maximum size is 500KB.")
            if blocked:
                raise FSError(BUSY_MESSAGE)
            if not lock.acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                self.storage.write_replicas(owner, file_id, data)
                digest = checksum(data)
                now = _now()

                def apply(files):
                    record = files.get(file_id)
                    if record is None:
                        raise FSError("File not found.")
                    record.update(size=len(data), checksum=digest, modified_at=now)

                self.metadata.update(apply)
            finally:
                lock.release()
        except FSError as err:
            OperationQueue.mark(file_name, entry_id, "failed")
            log_event(user, "WRITE_FILE", file_name, level, "FAILED", err.message)
            raise
        OperationQueue.mark(file_name, entry_id, "completed")
        log_event(user, "WRITE_FILE", file_name, level, "SUCCESS")

    def delete_file(self, session_id, file_name):
        user = self._session_user(session_id)
        _validate_name(file_name)
        entry = self._resolve(user, file_name)
        owner, file_id, level = entry["owner"], entry["file_id"], entry["permission"]
        entry_id, blocked = OperationQueue.enqueue(file_name, client_id_for_pid(os.getpid()), "DELETE_FILE")
        lock = self._lock_for(file_name)
        try:
            verify(user, ACTION_DELETE, owner, file_name, level)
            if blocked:
                raise FSError(BUSY_MESSAGE)
            if not lock.acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                self.storage.delete_replicas(owner, file_id)

                def apply(files):
                    files.pop(file_id, None)

                self.metadata.update(apply)
            finally:
                lock.release()
        except FSError as err:
            OperationQueue.mark(file_name, entry_id, "failed")
            log_event(user, "DELETE_FILE", file_name, level, "FAILED", err.message)
            raise
        OperationQueue.mark(file_name, entry_id, "completed")
        log_event(user, "DELETE_FILE", file_name, level, "SUCCESS")

    def search_files(self, session_id, keyword):
        user = self._session_user(session_id)
        if not keyword:
            raise FSError("Keyword must not be empty.")
        needle = keyword.lower()
        files = self.metadata.load()
        results = []
        for entry in sorted(files.values(), key=lambda e: e["file_id"]):
            if needle not in entry["file_name"].lower():
                continue
            if not is_allowed(ACTION_READ, user, entry["owner"], entry["permission"]):
                continue
            statuses = self.storage.replica_status(entry["owner"], entry["file_id"], entry["checksum"])
            results.append(
                {
                    "file_name": entry["file_name"],
                    "file_id": entry["file_id"],
                    "owner": entry["owner"],
                    "permission": entry["permission"],
                    "locations": [sid for sid, st in statuses.items() if st == OK],
                }
            )
        log_event(user, "SEARCH_FILES", keyword, None, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        user = self._session_user(session_id)
        target = owner or user or ANONYMOUS
        files = self.metadata.load()
        results = []
        for entry in sorted(files.values(), key=lambda e: e["file_id"]):
            if entry["owner"] != target:
                continue
            if not is_allowed(ACTION_READ, user, entry["owner"], entry["permission"]):
                continue
            statuses = self.storage.replica_status(entry["owner"], entry["file_id"], entry["checksum"])
            results.append(
                {
                    "file_name": entry["file_name"],
                    "file_id": entry["file_id"],
                    "owner": entry["owner"],
                    "permission": entry["permission"],
                    "size": entry.get("size", 0),
                    "replicas": statuses,
                }
            )
        log_event(user, "LIST_FILES", target, None, "SUCCESS", f"count={len(results)}")
        return results

    # ------------------------------------------------------ system operations
    def integrity_check(self):
        files = self.metadata.load()
        results = []
        for entry in sorted(files.values(), key=lambda e: e["file_id"]):
            statuses = self.storage.replica_status(entry["owner"], entry["file_id"], entry["checksum"])
            results.append(
                {
                    "file_id": entry["file_id"],
                    "file_name": entry["file_name"],
                    "replicas": statuses,
                    "consistency": consistency_of(statuses),
                }
            )
        log_event(SYSTEM_USER, "INTEGRITY_CHECK", None, None, "SUCCESS", f"files={len(results)}")
        return results

    def status(self):
        health = self.storage.health()
        files = self.metadata.load()
        distribution = {}
        for entry in files.values():
            distribution[entry["file_id"]] = self.storage.replica_status(
                entry["owner"], entry["file_id"], entry["checksum"]
            )
        servers = []
        for server in self.storage.servers:
            stored = sum(1 for statuses in distribution.values() if statuses.get(server.server_id) == OK)
            servers.append(
                {
                    "server_id": server.server_id,
                    "path": server.path,
                    "healthy": health.get(server.server_id, False),
                    "files_stored": stored,
                }
            )
        return {
            "storage_servers": servers,
            "active_sessions": self.sessions.count_active(),
            "max_clients": self.sessions.max_clients,
            "total_files": len(files),
            "file_distribution": {
                fid: [sid for sid, st in statuses.items() if st == OK]
                for fid, statuses in distribution.items()
            },
        }

    def initialize(self):
        ensure_directories()
        log_event(SYSTEM_USER, "INIT", None, None, "SUCCESS")

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_directories()
        log_event(SYSTEM_USER, "CLEANUP", None, None, "SUCCESS")
