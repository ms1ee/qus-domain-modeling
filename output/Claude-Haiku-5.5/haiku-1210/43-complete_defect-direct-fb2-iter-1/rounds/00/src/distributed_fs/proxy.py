"""Proxy server: coordinates sessions, permissions, locking and storage."""
import os
import string
import time

from distributed_fs import storage
from distributed_fs.config import (
    cleanup_user_data,
    ensure_default_configs,
    ensure_directories,
    init_system,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.paths import SERVER_NAMES, TEMP_DIR
from distributed_fs.permissions import (
    LEVELS,
    check_access,
    get_level,
    load_permissions,
    remove_level,
    set_level,
)
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import make_identifier
from distributed_fs.utils import safe_name, timestamp, write_json

BUSY_MESSAGE = "File is being written by another process. Please retry later."
ALLOWED_NAME_CHARS = set(string.ascii_letters + string.digits + "._-")


def validate_file_name(name):
    if (not name or name.startswith(".")
            or any(ch not in ALLOWED_NAME_CHARS for ch in name)):
        raise FSError("Invalid file name.")


class Proxy:
    """Central proxy between clients and storage servers."""

    def __init__(self):
        ensure_directories()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)

    # ----------------------------------------------------------- helpers
    def _session_user(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise FSError("Please login first.")
        return info["username"]

    def _acquire(self, identifier, shared=False, wait=False):
        lock = FileLock(f"file_{identifier}", self.timeout, shared=shared)
        if not lock.acquire(wait=wait):
            raise FSError(BUSY_MESSAGE)
        return lock

    def _run_queued(self, session_id, username, log_op, queue_op, target, action):
        """Record an operation in temp/ queue, run it, and log the outcome."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        info = self.sessions.get(session_id) or {}
        record = {
            "client_id": info.get("client_id"),
            "session_id": session_id,
            "timestamp": timestamp(),
            "request_time": time.time(),
            "operation": queue_op,
            "target": target,
            "status": "pending",
        }
        queue_path = os.path.join(
            TEMP_DIR, f"queue_{time.time_ns()}_{safe_name(session_id)}.json")
        write_json(queue_path, record)
        try:
            result, details = action()
        except FSError as exc:
            record["status"] = "failed"
            record["error"] = str(exc)
            write_json(queue_path, record)
            log_operation(username, log_op, target, "FAILED", str(exc))
            raise
        record["status"] = "completed"
        record["completed_at"] = timestamp()
        write_json(queue_path, record)
        log_operation(username, log_op, target, "SUCCESS", details)
        return result

    # ------------------------------------------------------ user / session
    def login(self, username, password):
        users = load_users()
        if username not in users:
            log_operation(username or "-", "LOGIN_FAILED", "-", "FAILED", "user not found")
            raise FSError("User does not exist.")
        if users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
            raise FSError("Incorrect password.")
        try:
            session_id = self.sessions.add(username)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username = self._session_user(session_id)
        self.sessions.remove(session_id)
        log_operation(username, "LOGOUT", "-", "SUCCESS", f"session={session_id}")

    # ------------------------------------------------------- file operations
    def create_file(self, session_id, file_name, permission):
        username = self._session_user(session_id)
        validate_file_name(file_name)
        level = (permission or "").lower()
        if level not in LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        identifier = make_identifier(username, file_name)

        def action():
            if storage.exists(username, file_name):
                raise FSError("File already exists.")
            lock = self._acquire(identifier)
            try:
                storage.write_replicas(username, file_name, "")
                set_level(identifier, level)
            finally:
                lock.release()
            return None, f"owner={username} permission={level}"

        self._run_queued(session_id, username, "CREATE_FILE", "create", identifier, action)

    def read_file(self, session_id, file_name):
        username = self._session_user(session_id)

        def action():
            owner, level = check_access(username, file_name, "read")
            lock = self._acquire(make_identifier(owner, file_name), shared=True, wait=True)
            try:
                content = storage.read_content(owner, file_name)
            finally:
                lock.release()
            return content, f"owner={owner} permission={level}"

        return self._run_queued(session_id, username, "READ_FILE", "read", file_name, action)

    def write_file(self, session_id, file_name, content):
        username = self._session_user(session_id)

        def action():
            if len(content.encode("utf-8")) > self.max_file_size:
                raise FSError(f"File exceeds the maximum size of {self.max_file_size} bytes.")
            owner, level = check_access(username, file_name, "write")
            lock = self._acquire(make_identifier(owner, file_name), wait=False)
            try:
                storage.write_replicas(owner, file_name, content)
            finally:
                lock.release()
            return None, f"owner={owner} permission={level}"

        self._run_queued(session_id, username, "WRITE_FILE", "write", file_name, action)

    def delete_file(self, session_id, file_name):
        username = self._session_user(session_id)

        def action():
            owner, level = check_access(username, file_name, "delete")
            identifier = make_identifier(owner, file_name)
            lock = self._acquire(identifier, wait=False)
            try:
                storage.delete_replicas(owner, file_name)
                remove_level(identifier)
            finally:
                lock.release()
            return None, f"owner={owner} permission={level}"

        self._run_queued(session_id, username, "DELETE_FILE", "delete", file_name, action)

    def search(self, session_id, keyword):
        username = self._session_user(session_id)
        needle = keyword.lower()
        perms = load_permissions()
        results = []
        for owner, name in sorted(storage.list_all_files()):
            if needle in name.lower():
                states = storage.replica_states(owner, name)
                results.append({
                    "owner": owner,
                    "name": name,
                    "locations": [s for s, v in states.items() if v == "present"],
                    "permission": perms.get(make_identifier(owner, name), "private"),
                })
        log_operation(username, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, target_user=None):
        username = self._session_user(session_id)
        target = target_user or username
        if target not in load_users():
            raise FSError("User not found.")
        perms = load_permissions()
        results = []
        for owner, name in sorted(storage.list_all_files()):
            if owner != target:
                continue
            identifier = make_identifier(owner, name)
            results.append({
                "name": name,
                "owner": owner,
                "permission": perms.get(identifier, "private"),
                "replicas": storage.replica_states(owner, name),
            })
        log_operation(username, "LIST_FILES", target, "SUCCESS", f"count={len(results)}")
        return results

    # ----------------------------------------------------- system operations
    def integrity(self, session_id=None):
        targets = set(storage.list_all_files())
        for identifier in load_permissions():
            if "_" in identifier:
                owner, name = identifier.split("_", 1)
                targets.add((owner, name))
        results = []
        for owner, name in sorted(targets):
            outcome = storage.integrity_check(owner, name)
            results.append({"owner": owner, "name": name, **outcome})
        log_operation(session_id and self.sessions.get(session_id) and
                      self.sessions.get(session_id)["username"] or "system",
                      "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(results)}")
        return results

    def status(self):
        files = {}
        for owner, name in sorted(storage.list_all_files()):
            states = storage.replica_states(owner, name)
            files[make_identifier(owner, name)] = [s for s, v in states.items() if v == "present"]
        return {
            "active_clients": self.sessions.list_active(),
            "storage_servers": storage.server_status(),
            "file_distribution": {s: len(storage.files_on_server(s)) for s in SERVER_NAMES},
            "total_files": len(files),
            "files": files,
        }

    def config(self):
        return dict(self.system_config)

    def init(self):
        init_system()
        self.system_config = load_system_config()
        return "System initialized."

    def cleanup(self):
        cleanup_user_data()
        return "System cleaned up."
