"""Proxy server: authentication, permission checks, metadata and storage coordination."""

import os
import re
import time
from contextlib import contextmanager

from distributed_fs.auth import SessionManager, UserStore
from distributed_fs.errors import DFSError
from distributed_fs.fsutil import checksum
from distributed_fs.locks import LockManager
from distributed_fs.oplog import OperationLogger
from distributed_fs.operation_queue import enqueue_operation
from distributed_fs.permissions import OP_DELETE, OP_READ, OP_WRITE, is_allowed, is_valid_level
from distributed_fs.settings import (
    MAX_FILE_BYTES,
    MAX_NAME_LENGTH,
    METADATA_FILE,
    PERMISSIONS_FILE,
    SESSIONS_FILE,
    ensure_layout,
    load_system_config,
)
from distributed_fs.shared_store import SharedJsonStore
from distributed_fs.storage import StorageManager

SYSTEM_USER = "system"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    """Coordinates every file operation. Methods raise DFSError on failure."""

    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.logger = OperationLogger()
        self.locks = LockManager(self.system_config["operation_timeout"])
        self.users = UserStore()
        self.sessions = SessionManager(
            SharedJsonStore(SESSIONS_FILE, "sessions", self.locks, dict, wait=5.0),
            self.system_config["max_clients"],
        )
        self.permissions = SharedJsonStore(PERMISSIONS_FILE, "permissions", self.locks, dict, wait=5.0)
        self.metadata = SharedJsonStore(METADATA_FILE, "metadata", self.locks, dict, wait=5.0)
        self.storage = StorageManager(self.system_config["storage_servers"])

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        if not session_id:
            raise DFSError("Not logged in. Please login first.")
        record = self.sessions.get(session_id)
        if record is None:
            raise DFSError("Session is invalid or expired. Please login again.")
        return record

    def _check(self, username, key, owner, permission, operation):
        allowed = is_allowed(owner, permission, username, operation)
        verdict = "GRANTED" if allowed else "DENIED"
        self.logger.log(username, "PERMISSION_CHECK", key, permission, f"{operation.upper()}_{verdict}")
        if not allowed:
            raise DFSError("Permission denied.")

    def _resolve(self, username, file_name):
        """Own file first, otherwise another user's file with the same name."""
        meta = self.metadata.read()
        own_key = f"{username}_{file_name}"
        if own_key in meta and isinstance(meta[own_key], dict):
            return own_key, meta[own_key]
        for key in sorted(meta):
            record = meta[key]
            if isinstance(record, dict) and record.get("name") == file_name:
                return key, record
        return None, None

    def _permission_of(self, key):
        entry = self.permissions.read().get(key)
        if isinstance(entry, dict) and is_valid_level(entry.get("permission")):
            return entry["permission"]
        return "private"

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or len(file_name) > MAX_NAME_LENGTH or not _NAME_RE.match(file_name):
            raise DFSError(
                "Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters)."
            )

    @contextmanager
    def _file_lock(self, key):
        """Exclusive write lock for one file. Does not wait: fails if another process holds it."""
        resource = f"file_{key}"
        if not self.locks.acquire(resource, wait=0.0):
            raise DFSError("File is being written by another process, please retry later.")
        try:
            yield
        finally:
            self.locks.release(resource)

    def _read_data(self, key, meta):
        """Return verified bytes for a file, recovering bad replicas when needed."""
        owner = meta["owner"]
        expected = meta.get("checksum", "")
        data, statuses, _ = self.storage.ensure_consistent(owner, key, expected, repair=False)
        if data is not None and all(state == "OK" for state in statuses.values()):
            return data
        # Degraded: repair under the file lock so that no writer is in progress.
        with self._file_lock(key):
            data, statuses, repaired = self.storage.ensure_consistent(owner, key, expected, repair=True)
            if repaired:
                self._set_replicas(key, [s for s, st in statuses.items() if st in ("OK", "REPAIRED")])
                self.logger.log(SYSTEM_USER, "RECOVER_REPLICA", key, "-", "SUCCESS", ",".join(repaired))
        if data is None:
            raise DFSError("File data is unavailable on all storage servers.")
        return data

    def _set_replicas(self, key, servers):
        def mutate(data):
            if key in data and isinstance(data[key], dict):
                data[key]["replicas"] = list(servers)

        self.metadata.update(mutate)

    # --------------------------------------------------------- authentication

    def login(self, username, password):
        status = self.users.check(username, password)
        if status == "NO_USER":
            self.logger.log(username or "-", "LOGIN_FAILED", "-", "-", "FAILED", "unknown user")
            raise DFSError("Login failed: user does not exist.")
        if status == "BAD_PASSWORD":
            self.logger.log(username, "LOGIN_FAILED", "-", "-", "FAILED", "wrong password")
            raise DFSError("Login failed: incorrect password.")
        pid = os.getpid()
        try:
            session_id = self.sessions.login(username, f"client_{pid}", pid)
        except DFSError as exc:
            self.logger.log(username, "LOGIN_FAILED", "-", "-", "FAILED", str(exc))
            raise
        self.logger.log(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        record = self._session(session_id)
        self.sessions.logout(session_id)
        self.logger.log(record["username"], "LOGOUT", "-", "-", "SUCCESS")

    # ------------------------------------------------------------ file access

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        if not is_valid_level(permission):
            self.logger.log(user, "CREATE_FILE", file_name, str(permission), "FAILED", "invalid permission")
            raise DFSError("Invalid permission level. Use one of: full, writable, readonly, private.")
        key = f"{user}_{file_name}"
        with self._file_lock(key):
            if key in self.metadata.read():
                self.logger.log(user, "CREATE_FILE", key, permission, "FAILED", "already exists")
                raise DFSError("File already exists.")
            data = b""
            replicas = self.storage.write_replicas(user, key, data)
            now = _now()
            record = {
                "name": file_name,
                "owner": user,
                "size": 0,
                "created_at": now,
                "modified_at": now,
                "checksum": checksum(data),
                "replicas": replicas,
            }
            self.metadata.update(lambda d: d.__setitem__(key, record))
            self.permissions.update(lambda d: d.__setitem__(key, {"owner": user, "permission": permission}))
        self.logger.log(user, "CREATE_FILE", key, permission, "SUCCESS")
        enqueue_operation(session["client_id"], "CREATE_FILE", key)
        return key

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        key, meta = self._resolve(user, file_name)
        if meta is None:
            self.logger.log(user, "READ_FILE", file_name, "-", "FAILED", "file not found")
            raise DFSError("File not found.")
        permission = self._permission_of(key)
        self._check(user, key, meta["owner"], permission, OP_READ)
        data = self._read_data(key, meta)
        self.logger.log(user, "READ_FILE", key, permission, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        data = str(content).encode("utf-8")
        if len(data) > MAX_FILE_BYTES:
            self.logger.log(user, "WRITE_FILE", file_name, "-", "FAILED", "size limit")
            raise DFSError("File exceeds the 500KB size limit.")
        key, meta = self._resolve(user, file_name)
        if meta is None:
            self.logger.log(user, "WRITE_FILE", file_name, "-", "FAILED", "file not found")
            raise DFSError("File not found.")
        permission = self._permission_of(key)
        self._check(user, key, meta["owner"], permission, OP_WRITE)
        digest = checksum(data)
        with self._file_lock(key):
            replicas = self.storage.write_replicas(meta["owner"], key, data)
            now = _now()

            def mutate(store):
                entry = store.get(key)
                if not isinstance(entry, dict):
                    raise DFSError("File not found.")
                entry.update(
                    {"size": len(data), "checksum": digest, "replicas": replicas, "modified_at": now}
                )

            self.metadata.update(mutate)
        self.logger.log(user, "WRITE_FILE", key, permission, "SUCCESS")
        enqueue_operation(session["client_id"], "WRITE_FILE", key)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        key, meta = self._resolve(user, file_name)
        if meta is None:
            self.logger.log(user, "DELETE_FILE", file_name, "-", "FAILED", "file not found")
            raise DFSError("File not found.")
        permission = self._permission_of(key)
        self._check(user, key, meta["owner"], permission, OP_DELETE)
        with self._file_lock(key):
            self.storage.remove_replicas(meta["owner"], key)
            self.metadata.update(lambda d: d.pop(key, None))
            self.permissions.update(lambda d: d.pop(key, None))
        self.logger.log(user, "DELETE_FILE", key, permission, "SUCCESS")
        enqueue_operation(session["client_id"], "DELETE_FILE", key)

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = str(keyword).lower()
        meta = self.metadata.read()
        stored = self.storage.stored_index()
        results = []
        for key in sorted(meta):
            info = meta[key]
            if not isinstance(info, dict) or needle not in str(info.get("name", "")).lower():
                continue
            permission = self._permission_of(key)
            if not is_allowed(info["owner"], permission, user, OP_READ):
                continue
            servers = ",".join(stored.get(key, [])) or "none"
            results.append(f"{info['name']}  owner={info['owner']}  servers={servers}")
        self.logger.log(user, "SEARCH_FILES", needle, "-", "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        meta = self.metadata.read()
        rows = []
        for key in sorted(meta):
            info = meta[key]
            if not isinstance(info, dict) or info.get("owner") != target:
                continue
            rows.append(
                {
                    "key": key,
                    "name": info.get("name", key),
                    "owner": target,
                    "permission": self._permission_of(key),
                    "size": info.get("size", 0),
                    "replicas": self.storage.check_replicas(target, key, info.get("checksum", "")),
                }
            )
        self.logger.log(user, "LIST_FILES", target, "-", "SUCCESS")
        return rows

    # ------------------------------------------------------ system operations

    def integrity_check(self):
        meta = self.metadata.read()
        report = []
        for key in sorted(meta):
            info = meta[key]
            if not isinstance(info, dict):
                continue
            owner = info.get("owner", "")
            try:
                with self._file_lock(key):
                    data, statuses, repaired = self.storage.ensure_consistent(
                        owner, key, info.get("checksum", ""), repair=True
                    )
                    if data is None:
                        verdict = "DATA LOST"
                    elif all(state in ("OK", "REPAIRED") for state in statuses.values()):
                        verdict = "REPAIRED" if repaired else "CONSISTENT"
                    else:
                        verdict = "PARTIAL"
                    if repaired:
                        for server in repaired:
                            statuses[server] = "REPAIRED"
                        self._set_replicas(key, [s for s, st in statuses.items() if st in ("OK", "REPAIRED")])
            except DFSError:
                statuses = {}
                verdict = "SKIPPED (file is being written)"
            self.logger.log(SYSTEM_USER, "INTEGRITY_CHECK", key, "-", verdict)
            report.append({"key": key, "name": info.get("name", key), "owner": owner,
                           "verdict": verdict, "replicas": statuses})
        return report

    def status(self):
        clients = [
            {
                "username": record.get("username"),
                "client_id": record.get("client_id"),
                "pid": record.get("pid"),
                "login_time": record.get("login_time"),
            }
            for record in self.sessions.active()
        ]
        stored = self.storage.stored_index()
        meta = self.metadata.read()
        files = []
        for key in sorted(meta):
            info = meta[key]
            if not isinstance(info, dict):
                continue
            files.append({"name": info.get("name", key), "owner": info.get("owner", ""),
                          "servers": stored.get(key, [])})
        return {
            "clients": clients,
            "max_clients": self.system_config["max_clients"],
            "servers": self.storage.server_status(),
            "files": files,
        }
