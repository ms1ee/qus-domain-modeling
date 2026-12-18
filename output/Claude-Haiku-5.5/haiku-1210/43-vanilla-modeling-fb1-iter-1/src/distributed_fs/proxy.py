"""Proxy server: sessions, permissions, concurrency control, and storage coordination."""
import os
import re
import shutil
import time
import uuid
from datetime import datetime

from distributed_fs.config import (
    PERMISSION_LEVELS,
    ensure_default_config,
    load_system_config,
    read_json,
    write_json,
)
from distributed_fs.errors import FSError, LockBusyError
from distributed_fs.locking import FileLock, is_locked
from distributed_fs.logger import log_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    METADATA_FILE,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
    USERS_FILE,
    ensure_base_dirs,
    queue_file_path,
)
from distributed_fs.storage import StorageManager, sha256_hex

FILE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
GLOBAL_LOCK = "global"
QUEUE_HISTORY_LIMIT = 100
NOT_LOGGED_IN = "Not logged in. Please login first."


def validate_file_name(file_name):
    """Ensure a file name is safe to use as a path component."""
    if not isinstance(file_name, str) or not FILE_NAME_RE.fullmatch(file_name):
        raise FSError(
            "Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters)."
        )


def _now_iso():
    return datetime.now().isoformat(timespec="seconds")


def _file_lock_name(file_id):
    return f"file_{file_id}"


def _is_allowed(requester, owner, level, action):
    """Evaluate access permission for an action on a file."""
    if requester == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return action in ("read", "write")
    if level == "readonly":
        return action == "read"
    return False  # private: owner only


def _is_pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _remove_path(path):
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.remove(path)
    except OSError:
        pass


class Proxy:
    """Central coordinator used by all clients."""

    def __init__(self):
        ensure_base_dirs()
        ensure_default_config()
        self.system_config = load_system_config()
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def _global(self):
        return FileLock(GLOBAL_LOCK, timeout=self.timeout, wait=True)

    @staticmethod
    def _load_meta():
        meta = read_json(METADATA_FILE, {})
        return meta if isinstance(meta, dict) else {}

    @staticmethod
    def _save_meta(meta):
        write_json(METADATA_FILE, meta)

    @staticmethod
    def _load_perms():
        perms = read_json(PERMISSIONS_FILE, {})
        return perms if isinstance(perms, dict) else {}

    @staticmethod
    def _save_perms(perms):
        write_json(PERMISSIONS_FILE, perms)

    @staticmethod
    def _load_sessions():
        sessions = read_json(SESSIONS_FILE, {})
        return sessions if isinstance(sessions, dict) else {}

    @staticmethod
    def _live_sessions(sessions):
        return {
            sid: info
            for sid, info in sessions.items()
            if isinstance(info, dict) and _is_pid_alive(info.get("pid"))
        }

    def _session(self, session_id):
        if not session_id:
            raise FSError(NOT_LOGGED_IN)
        session = self._load_sessions().get(session_id)
        if not isinstance(session, dict):
            raise FSError(NOT_LOGGED_IN)
        return session

    @staticmethod
    def _resolve(meta, username, file_name):
        """Find the file: current user's file first, then any other user's."""
        own_id = f"{username}_{file_name}"
        if own_id in meta and meta[own_id].get("owner") == username:
            return own_id
        for file_id in sorted(meta):
            if meta[file_id].get("file_name") == file_name:
                return file_id
        raise FSError("File not found.")

    def _check_permission(self, username, file_id, owner, action):
        level = self._load_perms().get(file_id, "private")
        allowed = _is_allowed(username, owner, level, action)
        log_operation(
            username,
            "PERMISSION_CHECK",
            file_id,
            "GRANTED" if allowed else "DENIED",
            f"action={action} permission_level={level} owner={owner}",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _queue_add(self, file_id, session, operation):
        entry = {
            "entry_id": uuid.uuid4().hex,
            "client_id": session.get("client_id"),
            "username": session.get("username"),
            "operation": operation,
            "request_timestamp": time.time(),
            "requested_at": _now_iso(),
            "status": "pending",
        }
        path = queue_file_path(file_id)
        with self._global():
            entries = read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            entries.append(entry)
            write_json(path, entries[-QUEUE_HISTORY_LIMIT:])
        return entry["entry_id"]

    def _queue_update(self, file_id, entry_id, status):
        path = queue_file_path(file_id)
        with self._global():
            entries = read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            for entry in entries:
                if isinstance(entry, dict) and entry.get("entry_id") == entry_id:
                    entry["status"] = status
                    entry["finished_at"] = _now_iso()
            write_json(path, entries[-QUEUE_HISTORY_LIMIT:])

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        """Authenticate a user and create a session. Returns the session ID."""
        users = read_json(USERS_FILE, {})
        if not isinstance(users, dict) or username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "user does not exist")
            raise FSError("User does not exist.")
        record = users[username] or {}
        if record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
            raise FSError("Incorrect password.")

        with self._global():
            sessions = self._live_sessions(self._load_sessions())
            if len(sessions) >= int(self.system_config["max_clients"]):
                write_json(SESSIONS_FILE, sessions)
                log_operation(username, "LOGIN_FAILED", "-", "FAILED", "maximum clients reached")
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": _now_iso(),
                "pid": os.getpid(),
            }
            write_json(SESSIONS_FILE, sessions)

        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client_id={client_id}")
        return session_id

    def logout(self, session_id):
        """End a session. Returns True if a session was removed."""
        with self._global():
            sessions = self._live_sessions(self._load_sessions())
            session = sessions.pop(session_id, None)
            write_json(SESSIONS_FILE, sessions)
        if session is None:
            return False
        log_operation(session.get("username"), "LOGOUT", "-", "SUCCESS",
                      f"client_id={session.get('client_id')}")
        return True

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        """Create an empty file owned by the session user."""
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        level = str(permission).lower()
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission level. Use one of: full, writable, readonly, private.")
        file_id = f"{user}_{file_name}"
        with self._global():
            meta = self._load_meta()
            if file_id in meta:
                raise FSError("File already exists.")
            data = b""
            self.storage.write_replicas(user, file_id, data)
            meta[file_id] = {
                "file_name": file_name,
                "owner": user,
                "created": _now_iso(),
                "modified": _now_iso(),
                "size": 0,
                "checksum": sha256_hex(data),
                "replicas": list(self.storage.server_ids),
            }
            self._save_meta(meta)
            perms = self._load_perms()
            perms[file_id] = level
            self._save_perms(perms)
        log_operation(user, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")

    def read_file(self, session_id, file_name):
        """Return file content as text."""
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        meta = self._load_meta()
        file_id = self._resolve(meta, user, file_name)
        record = meta[file_id]
        self._check_permission(user, file_id, record["owner"], "read")

        repair = not is_locked(_file_lock_name(file_id), self.timeout)
        states, data = self.storage.verify_and_repair(
            record["owner"], file_id, record.get("checksum"), repair=repair
        )
        if data is None:
            log_operation(user, "READ_FILE", file_id, "FAILED", "no intact replica")
            raise FSError("File content is unavailable: no intact replica exists.")
        recovered = [s for s, st in states.items() if st == "recovered"]
        log_operation(user, "READ_FILE", file_id, "SUCCESS", f"size={len(data)}")
        if recovered:
            log_operation(user, "RECOVERY", file_id, "RECOVERED", f"servers={','.join(recovered)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        """Replace the content of a file on all replicas."""
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError(f"File exceeds the {self.max_file_size // 1024}KB size limit.")

        meta = self._load_meta()
        file_id = self._resolve(meta, user, file_name)
        record = meta[file_id]
        self._check_permission(user, file_id, record["owner"], "write")

        lock = FileLock(_file_lock_name(file_id), timeout=self.timeout, wait=False)
        try:
            lock.acquire()
        except LockBusyError:
            log_operation(user, "WRITE_FILE", file_id, "BUSY", "file locked by another process")
            raise FSError("File is being written by another process. Please retry later.")
        written, errors = [], []
        try:
            entry_id = self._queue_add(file_id, session, "WRITE_FILE")
            try:
                written, errors = self.storage.write_replicas(record["owner"], file_id, data)
            except FSError:
                self._queue_update(file_id, entry_id, "failed")
                log_operation(user, "WRITE_FILE", file_id, "FAILED", "no replica written")
                raise
            with self._global():
                meta = self._load_meta()
                if file_id in meta:
                    meta[file_id].update({
                        "size": len(data),
                        "checksum": sha256_hex(data),
                        "modified": _now_iso(),
                    })
                    self._save_meta(meta)
            self._queue_update(file_id, entry_id, "completed")
        finally:
            lock.release()

        result = "SUCCESS" if not errors else "DEGRADED"
        log_operation(user, "WRITE_FILE", file_id, result,
                      f"size={len(data)} replicas_written={','.join(written)}")

    def delete_file(self, session_id, file_name):
        """Delete a file and all of its replicas."""
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        meta = self._load_meta()
        file_id = self._resolve(meta, user, file_name)
        record = meta[file_id]
        self._check_permission(user, file_id, record["owner"], "delete")

        lock = FileLock(_file_lock_name(file_id), timeout=self.timeout, wait=False)
        try:
            lock.acquire()
        except LockBusyError:
            log_operation(user, "DELETE_FILE", file_id, "BUSY", "file locked by another process")
            raise FSError("File is being written by another process. Please retry later.")
        try:
            with self._global():
                meta = self._load_meta()
                meta.pop(file_id, None)
                self._save_meta(meta)
                perms = self._load_perms()
                perms.pop(file_id, None)
                self._save_perms(perms)
            self.storage.delete_replicas(record["owner"], file_id)
        finally:
            lock.release()
        log_operation(user, "DELETE_FILE", file_id, "SUCCESS", "")

    def search_files(self, session_id, keyword):
        """Search readable files by name across all storage servers."""
        session = self._session(session_id)
        user = session["username"]
        needle = str(keyword).lower()
        meta = self._load_meta()
        perms = self._load_perms()
        results = []
        for file_id in sorted(meta):
            record = meta[file_id]
            if needle not in record.get("file_name", "").lower():
                continue
            if not _is_allowed(user, record["owner"], perms.get(file_id, "private"), "read"):
                continue
            results.append({
                "file_id": file_id,
                "file_name": record["file_name"],
                "owner": record["owner"],
                "locations": self.storage.present_replicas(record["owner"], file_id),
            })
        log_operation(user, "SEARCH_FILES", needle, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        """List files of a user with their distribution status."""
        session = self._session(session_id)
        user = session["username"]
        owner = owner or user
        users = read_json(USERS_FILE, {})
        if not isinstance(users, dict) or owner not in users:
            raise FSError(f"Unknown user: {owner}")
        meta = self._load_meta()
        perms = self._load_perms()
        entries = []
        for file_id in sorted(meta):
            record = meta[file_id]
            if record.get("owner") != owner:
                continue
            level = perms.get(file_id, "private")
            if not _is_allowed(user, owner, level, "read"):
                continue
            entries.append({
                "file_id": file_id,
                "file_name": record["file_name"],
                "owner": owner,
                "size": record.get("size", 0),
                "permission": level,
                "distribution": self.storage.replica_states(owner, file_id),
            })
        log_operation(user, "LIST_FILES", owner, "SUCCESS", f"count={len(entries)}")
        return entries

    # ------------------------------------------------------------------
    # System operations
    # ------------------------------------------------------------------
    def integrity_check(self):
        """Verify every file's replicas, repairing damaged ones when possible."""
        meta = self._load_meta()
        results = []
        for file_id in sorted(meta):
            record = meta[file_id]
            repair = not is_locked(_file_lock_name(file_id), self.timeout)
            states, data = self.storage.verify_and_repair(
                record["owner"], file_id, record.get("checksum"), repair=repair
            )
            if data is None:
                status = "lost"
            elif any(st == "recovered" for st in states.values()):
                status = "recovered"
            elif all(st == "ok" for st in states.values()):
                status = "consistent"
            else:
                status = "inconsistent"
            results.append({
                "file_id": file_id,
                "file_name": record["file_name"],
                "owner": record["owner"],
                "replicas": states,
                "status": status,
            })
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    def system_status(self):
        """Return active sessions, storage server health and file distribution."""
        sessions = self._live_sessions(self._load_sessions())
        meta = self._load_meta()
        files = []
        for file_id in sorted(meta):
            record = meta[file_id]
            files.append({
                "file_id": file_id,
                "file_name": record.get("file_name"),
                "owner": record.get("owner"),
                "locations": self.storage.present_replicas(record["owner"], file_id),
            })
        return {
            "active_sessions": len(sessions),
            "max_clients": int(self.system_config["max_clients"]),
            "sessions": [
                {
                    "session_id": sid,
                    "username": info.get("username"),
                    "client_id": info.get("client_id"),
                    "login_status": info.get("login_status"),
                    "login_time": info.get("login_time"),
                }
                for sid, info in sessions.items()
            ],
            "servers": self.storage.health_report(),
            "files": files,
        }

    def get_config(self):
        """Return core system configuration values."""
        return {
            "storage_server_count": len(self.storage.server_ids),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.system_config["operation_timeout"]),
            "max_file_size": self.max_file_size,
        }

    def init_system(self):
        """Create the directory structure and default configuration."""
        ensure_base_dirs()
        ensure_default_config()
        log_operation("system", "SYSTEM_INIT", "-", "SUCCESS", "")

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) while keeping config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                _remove_path(os.path.join(directory, name))
        ensure_base_dirs()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "")
