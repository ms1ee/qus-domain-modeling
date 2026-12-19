"""Proxy server: enforces sessions, permissions, replication, queueing and logging."""
import os
import re
import shutil
from contextlib import contextmanager

from distributed_fs.config import (
    MAX_FILE_BYTES,
    PERMISSION_LEVELS,
    ensure_config,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock
from distributed_fs.oplog import log_operation, log_permission_check
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_layout
from distributed_fs.permissions import get_level, is_allowed, remove_level, set_level
from distributed_fs.replicas import ReplicaManager, file_name_of, make_file_id
from distributed_fs.sessions import SessionManager

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
WRITE_BUSY_MESSAGE = "File is being written by another process, please retry later."


def _classify(states):
    """Classify the replica states of one file."""
    ok = [s for s in states if s["state"] == "ok"]
    if not ok:
        return "lost"
    if len(ok) < len(states):
        return "degraded"
    digests = {s["digest"] for s in ok}
    return "consistent" if len(digests) == 1 else "inconsistent"


class Proxy:
    """Central server that every client request passes through."""

    def __init__(self):
        ensure_layout()
        ensure_config()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.sessions = SessionManager(int(self.system_config.get("max_clients", 3)), self.timeout)
        self.replicas = ReplicaManager(self.system_config.get("storage_servers", ["server1", "server2"]))
        self.queue = OperationQueue()

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        """Authenticate a user and return a new session id."""
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED: invalid credentials")
            raise FSError("Invalid username or password.")
        session_id = self.sessions.login(username)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        """End a session."""
        session = self._session(session_id)
        self.sessions.logout(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        record = self.sessions.get(session_id)
        if record is None:
            raise FSError("Your session has expired. Please login again.")
        return record

    # ------------------------------------------------------------------
    # Name resolution, authorisation and helpers
    # ------------------------------------------------------------------
    def _check_name(self, file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 characters).")

    def _resolve(self, username, file_name):
        """Find the current user's file, or else another user's file with that name."""
        self._check_name(file_name)
        own = make_file_id(username, file_name)
        if self.replicas.exists(username, own):
            return username, own
        for owner in self.replicas.list_owners():
            if owner == username:
                continue
            candidate = make_file_id(owner, file_name)
            if self.replicas.exists(owner, candidate):
                return owner, candidate
        return None

    def _require_file(self, username, file_name):
        found = self._resolve(username, file_name)
        if found is None:
            raise FSError("File not found.")
        return found

    def _authorize(self, username, owner, file_id, operation):
        allowed, level = is_allowed(username, owner, file_id, operation)
        log_permission_check(username, operation, file_id, level, allowed)
        if not allowed:
            raise FSError("Permission denied.")
        return level

    def _can_read(self, username, item):
        return is_allowed(username, item["owner"], item["fid"], "READ_FILE")[0]

    @contextmanager
    def _write_guard(self, file_id, owner):
        lock = FileLock(f"file_{file_id}", owner=owner, timeout=self.timeout, wait=0)
        if not lock.acquire():
            raise FSError(WRITE_BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _queued(self, session, operation, file_id, parameters, action):
        path = self.queue.enqueue(session["client_id"], session["username"], operation, file_id, parameters)
        status = "FAILED"
        try:
            result = action()
            status = "DONE"
            return result
        except FSError as exc:
            log_operation(session["username"], operation, file_id, f"FAILED: {exc.message}")
            raise
        finally:
            self.queue.complete(path, status)

    def _all_files(self):
        items = []
        for owner in self.replicas.list_owners():
            for file_id, info in self.replicas.list_replicas(owner).items():
                items.append(
                    {
                        "owner": owner,
                        "fid": file_id,
                        "name": file_name_of(owner, file_id),
                        "servers": info["servers"],
                        "size": info["size"],
                    }
                )
        items.sort(key=lambda i: i["fid"])
        return items

    def _describe(self, item):
        return {
            "file_id": item["fid"],
            "name": item["name"],
            "owner": item["owner"],
            "permission": get_level(item["fid"]),
            "replicas": item["servers"],
            "size": item["size"],
        }

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        self._check_name(file_name)
        level = str(permission or "").lower()
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission level. Use one of: full, writable, readonly, private.")
        file_id = make_file_id(username, file_name)

        def action():
            with self._write_guard(file_id, session["client_id"]):
                if self.replicas.exists(username, file_id):
                    raise FSError("File already exists.")
                self.replicas.write(username, file_id, "")
                set_level(file_id, level)
            log_operation(username, "CREATE_FILE", file_id, "SUCCESS", level)

        self._queued(session, "CREATE_FILE", file_id, {"permission": level}, action)

    def read_file(self, session_id, file_name):
        """Return the content of a file after permission verification."""
        username = self._session(session_id)["username"]
        owner, file_id = self._require_file(username, file_name)
        level = self._authorize(username, owner, file_id, "READ_FILE")
        recovered = self.replicas.recover(owner, file_id)
        if recovered:
            log_operation(username, "RECOVER_REPLICA", file_id, f"RECOVERED: {','.join(recovered)}")
        content = self.replicas.read(owner, file_id)
        if content is None:
            log_operation(username, "READ_FILE", file_id, "FAILED: no healthy replica", level)
            raise FSError("File is unavailable: no healthy replica found.")
        log_operation(username, "READ_FILE", file_id, "SUCCESS", level)
        return content

    def authorize_read(self, session_id, file_name):
        """Verify read access without reading content (used for cache hits)."""
        username = self._session(session_id)["username"]
        owner, file_id = self._require_file(username, file_name)
        self._authorize(username, owner, file_id, "READ_FILE")
        return file_id

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        self._check_name(file_name)
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        size = len(content.encode("utf-8"))
        if size > MAX_FILE_BYTES:
            raise FSError("File exceeds the 500KB size limit.")
        owner, file_id = self._require_file(username, file_name)

        def action():
            level = self._authorize(username, owner, file_id, "WRITE_FILE")
            with self._write_guard(file_id, session["client_id"]):
                if not self.replicas.exists(owner, file_id):
                    raise FSError("File not found.")
                self.replicas.write(owner, file_id, content)
            log_operation(username, "WRITE_FILE", file_id, "SUCCESS", level)

        self._queued(session, "WRITE_FILE", file_id, {"size": size}, action)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        owner, file_id = self._require_file(username, file_name)

        def action():
            level = self._authorize(username, owner, file_id, "DELETE_FILE")
            with self._write_guard(file_id, session["client_id"]):
                self.replicas.delete(owner, file_id)
                remove_level(file_id)
            log_operation(username, "DELETE_FILE", file_id, "SUCCESS", level)

        self._queued(session, "DELETE_FILE", file_id, {}, action)

    def search_files(self, session_id, keyword):
        username = self._session(session_id)["username"]
        needle = str(keyword or "").lower()
        results = [
            self._describe(item)
            for item in self._all_files()
            if needle in item["name"].lower() and self._can_read(username, item)
        ]
        log_operation(username, "SEARCH_FILE", keyword, f"SUCCESS: {len(results)} match(es)")
        return results

    def list_files(self, session_id, owner=None):
        username = self._session(session_id)["username"]
        target = owner or username
        if target != username and target not in load_users():
            raise FSError("User not found.")
        results = [
            self._describe(item)
            for item in self._all_files()
            if item["owner"] == target and self._can_read(username, item)
        ]
        log_operation(username, "LIST_FILES", target, f"SUCCESS: {len(results)} file(s)")
        return results

    def integrity_check(self, session_id):
        username = self._session(session_id)["username"]
        report = []
        for item in self._all_files():
            owner, file_id = item["owner"], item["fid"]
            states = self.replicas.consistency(owner, file_id)
            status = _classify(states)
            if status == "degraded":
                recovered = self.replicas.recover(owner, file_id)
                states = self.replicas.consistency(owner, file_id)
                status = _classify(states)
                if recovered and status == "consistent":
                    status = "recovered"
            report.append(
                {
                    "file_id": file_id,
                    "name": item["name"],
                    "owner": owner,
                    "status": status,
                    "replicas": states,
                }
            )
        log_operation(username, "INTEGRITY_CHECK", "-", f"SUCCESS: {len(report)} file(s) checked")
        return report

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def system_status(self):
        sessions = sorted(
            self.sessions.active_sessions().values(),
            key=lambda s: str(s.get("login_time", "")),
        )
        files = [
            {
                "file_id": item["fid"],
                "name": item["name"],
                "owner": item["owner"],
                "replicas": item["servers"],
                "size": item["size"],
            }
            for item in self._all_files()
        ]
        return {
            "active_clients": sessions,
            "storage_servers": self.replicas.health_report(),
            "files": files,
        }

    def initialize(self):
        ensure_layout()
        ensure_config()

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/. Configuration is kept."""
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
        ensure_layout()
