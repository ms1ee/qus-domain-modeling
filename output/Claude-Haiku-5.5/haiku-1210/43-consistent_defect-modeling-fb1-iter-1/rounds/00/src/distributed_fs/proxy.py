"""Proxy server: sessions, access control, file locking, and storage coordination."""
import os
import shutil
import time
import uuid

from distributed_fs import permissions
from distributed_fs.errors import FSError
from distributed_fs.fileio import read_json, update_json
from distributed_fs.locking import ResourceLock
from distributed_fs.oplog import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    METADATA_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
    server_dir,
)
from distributed_fs.settings import ensure_config_files, load_system_config, load_users
from distributed_fs.storage import CONSISTENT, MISSING, CORRUPT, UNAVAILABLE, StorageCluster, checksum_of

BUSY_MESSAGE = "File is being written by another process. Please retry later."
MAX_CLIENTS_MESSAGE = "Maximum number of clients reached."
INVALID_CREDENTIALS_MESSAGE = "Invalid username or password."
NOT_LOGGED_IN_MESSAGE = "Please login first."
_INVALID_CHARS = set('/\\:*?"<>|')
_READ_ATTEMPTS = 3


def validate_file_name(name):
    if (not name or name in (".", "..") or name != name.strip()
            or len(name) > 128 or any(c in _INVALID_CHARS for c in name)):
        raise FSError("Invalid file name.")


def make_file_id(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_config_files()
        self.system_config = load_system_config()
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        for server in self.storage.server_names:
            os.makedirs(server_dir(server), exist_ok=True)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _pid_alive(pid):
        if pid <= 0:
            return False
        if os.name != "posix":
            return True
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            return True
        return True

    def _active_sessions(self, sessions):
        alive = {}
        for session_id, session in sessions.items():
            try:
                pid = int(session.get("pid", 0))
            except (TypeError, ValueError, AttributeError):
                pid = 0
            if self._pid_alive(pid):
                alive[session_id] = session
        return alive

    def _load_sessions(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _session(self, session_id):
        if not session_id:
            raise FSError(NOT_LOGGED_IN_MESSAGE)
        session = self._load_sessions().get(session_id)
        if not session or session.get("login_status") != "online":
            raise FSError(NOT_LOGGED_IN_MESSAGE)
        return session

    def _load_meta(self):
        data = read_json(METADATA_FILE, {})
        files = data.get("files", {}) if isinstance(data, dict) else {}
        return files if isinstance(files, dict) else {}

    def _update_meta(self, mutate):
        def wrapper(data):
            return mutate(data.setdefault("files", {}))
        return update_json(METADATA_FILE, "metadata", {"files": {}}, wrapper)

    def _resolve(self, user, file_name):
        """Find the current user's file first, else another user's file of that name."""
        files = self._load_meta()
        own_id = make_file_id(user, file_name)
        if own_id in files and files[own_id].get("owner") == user:
            return own_id, files[own_id]
        matches = sorted(fid for fid, meta in files.items() if meta.get("name") == file_name)
        if not matches:
            raise FSError("File not found.")
        return matches[0], files[matches[0]]

    def _level(self, file_id):
        return permissions.get_level(file_id)

    def _logged(self, user, operation, target, action):
        try:
            result = action()
        except FSError as exc:
            log_operation(user, operation, target, "FAILED", str(exc))
            raise
        log_operation(user, operation, target, "SUCCESS")
        return result

    def _with_file_lock(self, file_id, client_id, operation, action):
        """Run action while holding the per-file write lock, tracked in the operation queue."""
        queue = OperationQueue(file_id)
        entry_id = queue.enqueue(client_id, operation)
        lock = ResourceLock(file_id, self.operation_timeout)
        if not lock.acquire(wait=0):
            queue.set_status(entry_id, "rejected")
            raise FSError(BUSY_MESSAGE)
        try:
            queue.set_status(entry_id, "running")
            result = action()
            queue.set_status(entry_id, "done")
            return result
        except Exception:
            queue.set_status(entry_id, "failed")
            raise
        finally:
            lock.release()

    def _read_content(self, owner, file_id, checksum):
        last_error = None
        for _ in range(_READ_ATTEMPTS):
            try:
                return self.storage.read_best(owner, file_id, checksum)
            except FSError as exc:
                last_error = exc
                time.sleep(0.1)
        raise last_error

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        users = load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError(INVALID_CREDENTIALS_MESSAGE)

        session_id = uuid.uuid4().hex

        def mutate(data):
            sessions = data.get("sessions", {})
            if not isinstance(sessions, dict):
                sessions = {}
            alive = self._active_sessions(sessions)
            if len(alive) >= self.max_clients:
                raise FSError(MAX_CLIENTS_MESSAGE)
            alive[session_id] = {
                "username": username,
                "client_id": client_id,
                "login_status": "online",
                "login_time": _now(),
                "pid": os.getpid(),
            }
            data["sessions"] = alive

        try:
            update_json(SESSIONS_FILE, "sessions", {"sessions": {}}, mutate)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        def mutate(data):
            sessions = data.get("sessions", {})
            if not isinstance(sessions, dict):
                sessions = {}
            session = sessions.pop(session_id, None)
            data["sessions"] = sessions
            return session

        session = update_json(SESSIONS_FILE, "sessions", {"sessions": {}}, mutate)
        if session is None:
            raise FSError(NOT_LOGGED_IN_MESSAGE)
        log_operation(session.get("username"), "LOGOUT", "-", "SUCCESS")
        return session.get("username")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        user = self._session(session_id)["username"]
        client_id = self._session(session_id).get("client_id", "")
        validate_file_name(file_name)
        level = permissions.normalize_level(permission)
        file_id = make_file_id(user, file_name)

        def create_locked():
            if file_id in self._load_meta():
                raise FSError("File already exists.")
            now = _now()
            replicas = self.storage.write_replicas(user, file_id, b"")
            record = {
                "owner": user,
                "name": file_name,
                "size": 0,
                "checksum": checksum_of(b""),
                "created_at": now,
                "modified_at": now,
                "replicas": replicas,
            }

            def mutate(files):
                files[file_id] = record

            self._update_meta(mutate)
            permissions.set_level(file_id, level)

        def action():
            return self._with_file_lock(file_id, client_id, "CREATE_FILE", create_locked)

        self._logged(user, "CREATE_FILE", file_name, action)
        return "File created successfully."

    def read_file(self, session_id, file_name):
        user = self._session(session_id)["username"]

        def action():
            file_id, meta = self._resolve(user, file_name)
            permissions.check_access(user, meta["owner"], file_id, self._level(file_id), "read")
            data, repaired = self._read_content(meta["owner"], file_id, meta["checksum"])
            for server in repaired:
                log_operation(user, "RECOVER_REPLICA", file_id, "SUCCESS", f"server={server}")
            return data.decode("utf-8", errors="replace")

        return self._logged(user, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        client_id = session.get("client_id", "")

        def action():
            file_id, meta = self._resolve(user, file_name)
            permissions.check_access(user, meta["owner"], file_id, self._level(file_id), "write")
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise FSError("File exceeds the 500KB size limit.")
            owner = meta["owner"]
            return self._with_file_lock(
                file_id, client_id, "WRITE_FILE",
                lambda: self._write_locked(owner, file_id, data))

        self._logged(user, "WRITE_FILE", file_name, action)
        return "File written successfully."

    def _write_locked(self, owner, file_id, data):
        checksum = checksum_of(data)
        replicas = self.storage.write_replicas(owner, file_id, data)
        now = _now()

        def mutate(files):
            record = files.get(file_id)
            if record is None:
                raise FSError("File not found.")
            record.update(size=len(data), checksum=checksum, replicas=replicas, modified_at=now)

        self._update_meta(mutate)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        client_id = session.get("client_id", "")

        def action():
            file_id, meta = self._resolve(user, file_name)
            permissions.check_access(user, meta["owner"], file_id, self._level(file_id), "delete")
            owner = meta["owner"]
            return self._with_file_lock(
                file_id, client_id, "DELETE_FILE",
                lambda: self._delete_locked(owner, file_id))

        self._logged(user, "DELETE_FILE", file_name, action)
        return "File deleted successfully."

    def _delete_locked(self, owner, file_id):
        self.storage.remove_replicas(owner, file_id)

        def mutate(files):
            files.pop(file_id, None)

        self._update_meta(mutate)
        permissions.remove_level(file_id)

    def search_files(self, session_id, keyword):
        user = self._session(session_id)["username"]
        if not keyword:
            raise FSError("Keyword is required.")
        needle = keyword.lower()

        def action():
            files = self._load_meta()
            locations = self.storage.scan_locations()
            results = []
            for file_id, meta in sorted(files.items()):
                if needle not in str(meta.get("name", "")).lower():
                    continue
                if not permissions.is_allowed(user, meta["owner"], self._level(file_id), "read"):
                    continue
                results.append({
                    "file_id": file_id,
                    "name": meta.get("name"),
                    "owner": meta.get("owner"),
                    "locations": locations.get(file_id, []),
                })
            return results

        return self._logged(user, "SEARCH_FILES", keyword, action)

    def list_files(self, session_id, owner=None):
        user = self._session(session_id)["username"]
        target = owner or user

        def action():
            files = self._load_meta()
            result = []
            for file_id, meta in sorted(files.items()):
                if meta.get("owner") != target:
                    continue
                level = self._level(file_id)
                if not permissions.is_allowed(user, target, level, "read"):
                    continue
                statuses = self.storage.replica_statuses(target, file_id, meta.get("checksum"))
                result.append({
                    "name": meta.get("name"),
                    "owner": target,
                    "permission": level,
                    "size": meta.get("size", 0),
                    "distribution": statuses,
                })
            return result

        return self._logged(user, "LIST_FILES", target, action)

    # ------------------------------------------------------------------
    # Integrity, status, configuration, system management
    # ------------------------------------------------------------------
    def _check_and_repair(self, owner, file_id, checksum):
        statuses = self.storage.replica_statuses(owner, file_id, checksum)
        if all(state == CONSISTENT for state in statuses.values()):
            return statuses, []
        try:
            _, repaired = self.storage.read_best(owner, file_id, checksum, repair_corrupt=True)
        except FSError:
            return statuses, []
        return self.storage.replica_statuses(owner, file_id, checksum), repaired

    def integrity_check(self, session_id=None):
        user = "system"
        if session_id:
            user = self._session(session_id)["username"]
        files = self._load_meta()
        lines = []
        for file_id, meta in sorted(files.items()):
            lock = ResourceLock(file_id, self.operation_timeout)
            if not lock.acquire(wait=0):
                lines.append(f"{file_id}: BUSY (being written, retry later)")
                continue
            try:
                statuses, repaired = self._check_and_repair(meta.get("owner"), file_id, meta.get("checksum"))
            finally:
                lock.release()
            detail = ", ".join(f"{server}={state}" for server, state in statuses.items())
            all_ok = all(state == CONSISTENT for state in statuses.values())
            if all_ok and repaired:
                label = "RECOVERED"
            elif all_ok:
                label = "CONSISTENT"
            elif not any(state in (MISSING, CORRUPT) for state in statuses.values()):
                label = "DEGRADED"
            else:
                label = "INCONSISTENT"
            line = f"{file_id}: {label} ({detail})"
            if repaired:
                line += f"; repaired: {', '.join(repaired)}"
            lines.append(line)
        log_operation(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(files)}")
        if not lines:
            lines.append("No files to check.")
        return lines

    def status(self):
        sessions = self._active_sessions(self._load_sessions())
        files = self._load_meta()
        locations = self.storage.scan_locations()
        servers = {}
        distribution = {}
        for server in self.storage.server_names:
            servers[server] = "online" if self.storage.is_healthy(server) else "offline"
            distribution[server] = sum(1 for fid in files if server in locations.get(fid, []))
        return {
            "active_sessions": len(sessions),
            "max_clients": self.max_clients,
            "servers": servers,
            "distribution": distribution,
            "total_files": len(files),
        }

    def get_config(self):
        return {
            "storage_servers": len(self.storage.server_names),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }

    def init_system(self):
        ensure_config_files()
        for server in self.storage.server_names:
            os.makedirs(server_dir(server), exist_ok=True)
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        for server in self.storage.server_names:
            os.makedirs(server_dir(server), exist_ok=True)
        permissions.reset_levels()
        return "System cleaned up."


def _clear_directory(directory):
    """Delete everything inside directory but keep the directory itself."""
    os.makedirs(directory, exist_ok=True)
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            pass
