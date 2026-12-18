"""Proxy server: validates requests, enforces permissions and coordinates storage servers."""

import os
import shutil

from distributed_fs.auth import authenticate
from distributed_fs.common import (
    BUSY_MESSAGE,
    CLIENTS_DIR,
    DFSError,
    LOGS_DIR,
    PERMISSION_DENIED_MESSAGE,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    current_client_id,
    ensure_default_configs,
    ensure_directories,
    load_system_config,
    make_file_id,
    now_iso,
    sha256_bytes,
    validate_file_name,
)
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import QueuedOperation
from distributed_fs.permissions import PermissionStore, is_allowed
from distributed_fs.session import SessionManager
from distributed_fs.storage import MetadataStore, StorageCluster


class Proxy:
    def __init__(self):
        ensure_default_configs()
        self.system_config = load_system_config()
        self.storage_servers = list(self.system_config["storage_servers"])
        ensure_directories(self.storage_servers)
        self.storage = StorageCluster(self.storage_servers)
        self.metadata = MetadataStore()
        self.permissions = PermissionStore()
        self.sessions = SessionManager(self.system_config["max_clients"])

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            raise DFSError("Not logged in. Please login first.")
        return record

    def _resolve(self, username, file_name):
        """Find a file: the user's own file first, otherwise another user's file."""
        validate_file_name(file_name)
        record = self.metadata.get(make_file_id(username, file_name))
        if record:
            return record
        for _, rec in sorted(self.metadata.all().items()):
            if rec.get("file_name") == file_name:
                return rec
        raise DFSError("File not found.")

    def _authorize(self, record, username, action, client_id):
        """Check permission for an action; logs the check. Returns the level used."""
        file_id = record["file_id"]
        if username == record["owner"]:
            level = "owner"
        else:
            level = self.permissions.get(file_id) or "private"
        granted = is_allowed(level, action)
        log_operation(username, "PERMISSION_CHECK", file_id, level,
                      "GRANTED" if granted else "DENIED", client_id, detail=f"action={action}")
        if not granted:
            raise DFSError(PERMISSION_DENIED_MESSAGE)
        return level

    def _recover(self, record):
        """Read and verify the file from any good replica and repair bad copies.

        Returns (data_bytes_or_None, states_dict, repaired_servers_list).
        """
        owner = record["owner"]
        file_id = record["file_id"]
        checksum = record["checksum"]
        states = {}
        good = None
        for server in self.storage_servers:
            state, data = self.storage.inspect(server, owner, file_id, checksum)
            states[server] = state
            if state == "ok" and good is None:
                good = data
        if good is None:
            return None, states, []
        repaired = []
        for server, state in states.items():
            if state in ("missing", "corrupt") and self.storage.write_bytes(server, owner, file_id, good):
                states[server] = "repaired"
                repaired.append(server)
        if repaired:
            record["replicas"] = [s for s in self.storage_servers
                                  if states[s] in ("ok", "repaired")]
            self.metadata.put(file_id, record)
        return good, states, repaired

    @staticmethod
    def _log_failure(username, operation, target, level, client_id, exc):
        log_operation(username, operation, target, level, f"FAILED: {exc}", client_id)

    # ------------------------------------------------------- session management
    def login(self, username, password):
        username = (username or "").strip()
        client_id = current_client_id()
        if not username or not authenticate(username, password):
            log_operation(username or "-", "LOGIN_FAILED", "-", None,
                          "FAILED: invalid username or password", client_id)
            raise DFSError("Login failed: invalid username or password.")
        try:
            session_id, record = self.sessions.create(username)
        except DFSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", None, f"FAILED: {exc}", client_id)
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", None, "SUCCESS", record["client_id"])
        return session_id

    def logout(self, session_id):
        record = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(record["username"], "LOGOUT", "-", None, "SUCCESS", record["client_id"])

    # --------------------------------------------------------- file operations
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        file_id = None
        try:
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise DFSError("Invalid permission level. Use full, writable, readonly or private.")
            file_id = make_file_id(user, file_name)
            with QueuedOperation(client_id, "CREATE_FILE", user, file_id):
                with FileLock(f"file_{file_id}", client_id, wait=False, busy_message=BUSY_MESSAGE):
                    if self.metadata.get(file_id) is not None:
                        raise DFSError("File already exists.")
                    data = b""
                    written = self.storage.write_all(user, file_id, data)
                    if not written:
                        raise DFSError("No storage server is available.")
                    now = now_iso()
                    self.metadata.put(file_id, {
                        "file_id": file_id,
                        "file_name": file_name,
                        "owner": user,
                        "size": 0,
                        "checksum": sha256_bytes(data),
                        "created_at": now,
                        "updated_at": now,
                        "replicas": written,
                    })
                    self.permissions.set(file_id, permission)
        except DFSError as exc:
            self._log_failure(user, "CREATE_FILE", file_id or file_name, permission, client_id, exc)
            raise
        log_operation(user, "CREATE_FILE", file_id, permission, "SUCCESS", client_id)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        record = None
        level = None
        try:
            record = self._resolve(user, file_name)
            level = self._authorize(record, user, "read", client_id)
            data, _, _ = self._recover(record)
            if data is None:
                raise DFSError("No valid replica of this file is available.")
        except DFSError as exc:
            self._log_failure(user, "READ_FILE", file_name, level, client_id, exc)
            raise
        log_operation(user, "READ_FILE", record["file_id"], level, "SUCCESS", client_id)
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        level = None
        file_id = None
        try:
            if not isinstance(content, str):
                raise DFSError("File content must be text.")
            data = content.encode("utf-8")
            if len(data) > self.system_config["max_file_size"]:
                raise DFSError("File exceeds the 500KB size limit.")
            record = self._resolve(user, file_name)
            file_id = record["file_id"]
            level = self._authorize(record, user, "write", client_id)
            with QueuedOperation(client_id, "WRITE_FILE", user, file_id):
                with FileLock(f"file_{file_id}", client_id, wait=False, busy_message=BUSY_MESSAGE):
                    written = self.storage.write_all(record["owner"], file_id, data)
                    if not written:
                        raise DFSError("No storage server is available.")
                    record.update({
                        "size": len(data),
                        "checksum": sha256_bytes(data),
                        "updated_at": now_iso(),
                        "replicas": written,
                    })
                    self.metadata.put(file_id, record)
        except DFSError as exc:
            self._log_failure(user, "WRITE_FILE", file_id or file_name, level, client_id, exc)
            raise
        log_operation(user, "WRITE_FILE", file_id, level, "SUCCESS", client_id)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        level = None
        file_id = None
        try:
            record = self._resolve(user, file_name)
            file_id = record["file_id"]
            level = self._authorize(record, user, "delete", client_id)
            with QueuedOperation(client_id, "DELETE_FILE", user, file_id):
                with FileLock(f"file_{file_id}", client_id, wait=False, busy_message=BUSY_MESSAGE):
                    self.storage.delete_all(record["owner"], file_id)
                    self.metadata.remove(file_id)
                    self.permissions.remove(file_id)
        except DFSError as exc:
            self._log_failure(user, "DELETE_FILE", file_id or file_name, level, client_id, exc)
            raise
        log_operation(user, "DELETE_FILE", file_id, level, "SUCCESS", client_id)

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        keyword = (keyword or "").strip()
        if not keyword:
            raise DFSError("Search keyword must not be empty.")
        results = []
        for file_id, rec in sorted(self.metadata.all().items()):
            if keyword.lower() not in rec["file_name"].lower():
                continue
            if rec["owner"] == user:
                level = "owner"
            else:
                level = self.permissions.get(file_id) or "private"
            locations = [s for s in self.storage_servers
                         if self.storage.replica_state(s, rec["owner"], file_id) == "present"]
            results.append({
                "file_name": rec["file_name"],
                "owner": rec["owner"],
                "file_id": file_id,
                "locations": locations,
                "accessible": is_allowed(level, "read"),
            })
        log_operation(user, "SEARCH_FILES", keyword, None,
                      f"SUCCESS: {len(results)} match(es)", client_id)
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        target = owner or user
        result = []
        for file_id, rec in sorted(self.metadata.all().items()):
            if rec["owner"] != target:
                continue
            distribution = {s: self.storage.replica_state(s, rec["owner"], file_id)
                            for s in self.storage_servers}
            result.append({
                "file_name": rec["file_name"],
                "owner": rec["owner"],
                "file_id": file_id,
                "size": rec.get("size", 0),
                "permission": self.permissions.get(file_id) or "private",
                "distribution": distribution,
            })
        log_operation(user, "LIST_FILES", target, None, f"SUCCESS: {len(result)} file(s)", client_id)
        return result

    # ------------------------------------------------------ system operations
    def integrity_check(self):
        """Verify every file's replicas, repair bad copies and return report lines."""
        lines = []
        for file_id, _ in sorted(self.metadata.all().items()):
            try:
                with FileLock(f"file_{file_id}", current_client_id(), wait=True):
                    current = self.metadata.get(file_id)
                    if current is None:
                        continue
                    data, states, repaired = self._recover(current)
            except DFSError as exc:
                lines.append(f"{file_id}: BUSY ({exc})")
                continue
            if data is None:
                status = "UNRECOVERABLE"
            elif all(st in ("ok", "repaired") for st in states.values()):
                status = "REPAIRED" if repaired else "CONSISTENT"
            else:
                status = "DEGRADED"
            detail = ", ".join(f"{s}={st}" for s, st in states.items())
            lines.append(f"{file_id}: {status} [{detail}]")
            log_operation("system", "INTEGRITY_CHECK", file_id, None, status)
        if not lines:
            lines.append("No files to check.")
        return lines

    def status(self):
        active = [{"client_id": r.get("client_id"), "username": r.get("username"),
                   "login_time": r.get("login_time"), "pid": r.get("pid")}
                  for r in self.sessions.list_active()]
        servers = {s: {"status": self.storage.health_report()[s],
                       "files": self.storage.count_files(s)}
                   for s in self.storage_servers}
        return {
            "active_clients": active,
            "max_clients": self.system_config["max_clients"],
            "servers": servers,
            "total_files": len(self.metadata.all()),
        }

    def config_info(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_default_configs()
        ensure_directories(self.storage_servers)
        log_operation("system", "INIT", "-", None, "SUCCESS")

    def cleanup_system(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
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
        ensure_directories(self.storage_servers)
        log_operation("system", "CLEANUP", "-", None, "SUCCESS")
