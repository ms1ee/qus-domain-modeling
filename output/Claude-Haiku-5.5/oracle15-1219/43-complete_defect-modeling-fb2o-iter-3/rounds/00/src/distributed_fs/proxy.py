"""Proxy server: sessions, access control, concurrency control and storage coordination."""

import datetime
import os
import uuid
from contextlib import contextmanager

from distributed_fs import access
from distributed_fs.config import (
    SESSIONS_FILE,
    USERS_FILE,
    ensure_layout,
    load_system_config,
    read_json,
    write_json,
)
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.op_queue import enqueue_operation, update_operation
from distributed_fs.storage import (
    StorageCluster,
    checksum,
    load_metadata,
    make_file_id,
    resolve_file_id,
    save_metadata,
)

FILE_LOCK_WAIT = 1.0
REGISTRY_LOCK_WAIT = 5.0
SESSION_LOCK_WAIT = 5.0
FILE_BUSY_MESSAGE = "File is being written by another process, please retry later."
SYSTEM_BUSY_MESSAGE = "System is busy, please retry later."
MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."


def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _client_alive(client_id):
    """Best-effort check whether the process owning a client id is still alive."""
    parts = str(client_id).split("_")
    if len(parts) < 2 or not parts[1].isdigit():
        return True
    pid = int(parts[1])
    if pid == os.getpid() or os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _validate_name(file_name):
    if (
        not file_name
        or file_name in (".", "..")
        or file_name.startswith(".")
        or any(ch in file_name for ch in '/\\:*?"<>|')
    ):
        raise FSError("Invalid file name.")
    return file_name


def _fail(user, operation, target, message, level="-"):
    log_operation(user, operation, target, f"FAILED: {message}", level)
    return FSError(message)


class Proxy:
    """Central coordinator between clients and storage servers."""

    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(self.system_config["storage_servers"])

    # ------------------------------------------------------------------ helpers
    @contextmanager
    def _lock(self, resource, owner, wait_seconds, busy_message):
        lock = FileLock(resource, owner, self.operation_timeout)
        if not lock.acquire(wait_seconds):
            raise FSError(busy_message)
        try:
            yield
        finally:
            lock.release()

    def _session(self, session_id):
        """Return (username, client_id) for an online session."""
        sessions = read_json(SESSIONS_FILE, {}) or {}
        session = sessions.get(session_id) if session_id else None
        if not session or session.get("login_status") != "online":
            raise FSError("Please login first.")
        return session["username"], session["client_id"]

    def _authorize(self, user, file_id, owner, operation, operation_label):
        level = access.get_level(file_id)
        if not access.check_permission(user, file_id, owner, operation):
            log_operation(user, operation_label, file_id, "DENIED", level)
            raise FSError("Permission denied.")
        return level

    # ----------------------------------------------------------------- sessions
    def login(self, username, password, client_id):
        """Authenticate a user and create a session; return the session id."""
        users = read_json(USERS_FILE, {}) or {}
        if username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED: user not found")
            raise FSError("User not found.")
        if users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED: incorrect password")
            raise FSError("Incorrect password.")

        with self._lock("sessions", client_id, SESSION_LOCK_WAIT, SYSTEM_BUSY_MESSAGE):
            sessions = read_json(SESSIONS_FILE, {}) or {}
            for session in sessions.values():
                if session.get("login_status") == "online" and not _client_alive(session.get("client_id", "")):
                    session["login_status"] = "offline"
            online = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(online) >= self.max_clients:
                raise FSError(MAX_CLIENTS_MESSAGE)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": _now_iso(),
            }
            write_json(SESSIONS_FILE, sessions)

        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", extra=f"client={client_id}")
        return session_id

    def logout(self, session_id):
        """Mark a session offline. Returns True if a session was closed."""
        with self._lock("sessions", "logout", SESSION_LOCK_WAIT, SYSTEM_BUSY_MESSAGE):
            sessions = read_json(SESSIONS_FILE, {}) or {}
            session = sessions.get(session_id)
            if not session or session.get("login_status") != "online":
                return False
            session["login_status"] = "offline"
            username = session.get("username")
            write_json(SESSIONS_FILE, sessions)
        log_operation(username, "LOGOUT", "-", "SUCCESS")
        return True

    # -------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        user, client_id = self._session(session_id)
        name = _validate_name(file_name)
        level = (permission or "").lower()
        if not access.is_valid_level(level):
            raise _fail(user, "CREATE_FILE", name, "Invalid permission. Use full, writable, readonly or private.")
        file_id = make_file_id(user, name)

        with self._lock(f"file_{file_id}", client_id, FILE_LOCK_WAIT, FILE_BUSY_MESSAGE):
            with self._lock("metadata", client_id, REGISTRY_LOCK_WAIT, SYSTEM_BUSY_MESSAGE):
                metadata = load_metadata()
                if file_id in metadata:
                    raise _fail(user, "CREATE_FILE", file_id, "File already exists.", level)
                replicas = self.storage.write_replicas(file_id, user, "")
                now = _now_iso()
                metadata[file_id] = {
                    "file_name": name,
                    "owner": user,
                    "created": now,
                    "updated": now,
                    "size": 0,
                    "checksum": checksum(""),
                    "replicas": replicas,
                }
                save_metadata(metadata)
                access.set_permission(file_id, level)

        log_operation(user, "CREATE_FILE", file_id, "SUCCESS", level)
        return "File created successfully."

    def read_file(self, session_id, file_name):
        user, _client_id = self._session(session_id)
        metadata = load_metadata()
        file_id = resolve_file_id(user, file_name, metadata)
        if file_id is None:
            raise _fail(user, "READ_FILE", file_name, "File not found.")
        entry = metadata[file_id]
        level = self._authorize(user, file_id, entry["owner"], "read", "READ_FILE")
        try:
            content, repaired = self.storage.read_content(file_id, entry)
        except FSError as exc:
            raise _fail(user, "READ_FILE", file_id, exc.message, level)
        for server in repaired:
            log_operation("system", "RECOVER_REPLICA", file_id, "SUCCESS", extra=f"server={server}")
        log_operation(user, "READ_FILE", file_id, "SUCCESS", level)
        return content

    def write_file(self, session_id, file_name, content):
        user, client_id = self._session(session_id)
        metadata = load_metadata()
        file_id = resolve_file_id(user, file_name, metadata)
        if file_id is None:
            raise _fail(user, "WRITE_FILE", file_name, "File not found.")
        owner = metadata[file_id]["owner"]
        level = self._authorize(user, file_id, owner, "write", "WRITE_FILE")

        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise _fail(user, "WRITE_FILE", file_id, "File exceeds the 500KB size limit.", level)

        entry_id = enqueue_operation(client_id, "WRITE_FILE", file_id, user)
        try:
            with self._lock(f"file_{file_id}", client_id, FILE_LOCK_WAIT, FILE_BUSY_MESSAGE):
                replicas = self.storage.write_replicas(file_id, owner, content)
                with self._lock("metadata", client_id, REGISTRY_LOCK_WAIT, SYSTEM_BUSY_MESSAGE):
                    metadata = load_metadata()
                    if file_id in metadata:
                        metadata[file_id].update(
                            {
                                "updated": _now_iso(),
                                "size": size,
                                "checksum": checksum(content),
                                "replicas": replicas,
                            }
                        )
                        save_metadata(metadata)
        except FSError as exc:
            update_operation(entry_id, "FAILED")
            raise _fail(user, "WRITE_FILE", file_id, exc.message, level)

        update_operation(entry_id, "DONE")
        log_operation(user, "WRITE_FILE", file_id, "SUCCESS", level)
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        user, client_id = self._session(session_id)
        metadata = load_metadata()
        file_id = resolve_file_id(user, file_name, metadata)
        if file_id is None:
            raise _fail(user, "DELETE_FILE", file_name, "File not found.")
        owner = metadata[file_id]["owner"]
        level = self._authorize(user, file_id, owner, "delete", "DELETE_FILE")

        with self._lock(f"file_{file_id}", client_id, FILE_LOCK_WAIT, FILE_BUSY_MESSAGE):
            with self._lock("metadata", client_id, REGISTRY_LOCK_WAIT, SYSTEM_BUSY_MESSAGE):
                self.storage.remove_replicas(file_id, owner)
                metadata = load_metadata()
                metadata.pop(file_id, None)
                save_metadata(metadata)
                access.remove_permission(file_id)

        log_operation(user, "DELETE_FILE", file_id, "SUCCESS", level)
        return "File deleted successfully."

    def search(self, session_id, keyword):
        user, _client_id = self._session(session_id)
        if not keyword:
            raise FSError("Keyword is required.")
        results = self.storage.search(keyword)
        log_operation(user, "SEARCH_FILES", keyword, "SUCCESS", extra=f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        user, _client_id = self._session(session_id)
        target = owner or user
        metadata = load_metadata()
        permissions = access.load_permissions()
        total = len(self.storage.server_names)
        result = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            if entry.get("owner") != target:
                continue
            servers = self.storage.locations(file_id, target)
            if len(servers) == total:
                distribution = "complete"
            elif servers:
                distribution = "partial"
            else:
                distribution = "missing"
            result.append(
                {
                    "file_id": file_id,
                    "file_name": entry.get("file_name", file_id),
                    "owner": target,
                    "permission": permissions.get(file_id, access.DEFAULT_LEVEL),
                    "size": entry.get("size", 0),
                    "replicas": servers,
                    "distribution": distribution,
                }
            )
        log_operation(user, "LIST_FILES", target, "SUCCESS", extra=f"count={len(result)}")
        return result

    # ----------------------------------------------------------- system views
    def status(self):
        sessions = read_json(SESSIONS_FILE, {}) or {}
        active = []
        for session in sessions.values():
            if session.get("login_status") == "online" and _client_alive(session.get("client_id", "")):
                active.append(
                    {
                        "session_id": session.get("session_id"),
                        "client_id": session.get("client_id"),
                        "username": session.get("username"),
                        "login_time": session.get("login_time"),
                    }
                )
        metadata = load_metadata()
        distribution = {}
        for file_id in sorted(metadata):
            owner = metadata[file_id].get("owner", "")
            distribution[file_id] = self.storage.locations(file_id, owner)
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "storage_servers": self.storage.health_report(),
            "file_distribution": distribution,
        }

    def integrity_check(self):
        metadata = load_metadata()
        results = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            states, good = self.storage.inspect(file_id, entry)
            if good is None:
                status = "unrecoverable"
                repaired = []
            else:
                repaired = self.storage.repair(file_id, entry, states, good)
                if repaired:
                    status = "recovered"
                elif all(state == "ok" for state in states.values()):
                    status = "consistent"
                else:
                    status = "degraded"
            log_operation("system", "INTEGRITY_CHECK", file_id, status.upper())
            results.append({"file_id": file_id, "status": status, "replicas": states, "repaired": repaired})
        return results
