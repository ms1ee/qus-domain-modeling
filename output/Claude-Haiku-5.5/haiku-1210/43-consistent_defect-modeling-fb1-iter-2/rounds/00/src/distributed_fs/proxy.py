"""Proxy server: authentication, permission checks, concurrency control,
replica management and coordination of storage servers."""

import os
import shutil

from distributed_fs import op_queue, sessions
from distributed_fs.config_store import (
    ensure_default_configs,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.filelock import (
    WRITE_BUSY_MESSAGE,
    FileLock,
    release,
    try_acquire,
)
from distributed_fs.logger import log_event
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    ensure_directories,
    write_lock_file,
)
from distributed_fs.permissions import (
    check_access,
    get_permission,
    normalize_permission,
    remove_permission,
    set_permission,
)
from distributed_fs.storage import (
    StorageCluster,
    make_file_id,
    validate_file_name,
)


class Proxy:
    def __init__(self):
        ensure_directories()
        ensure_default_configs()
        self.system_config = load_system_config()
        ensure_directories(self.system_config["storage_servers"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.max_file_size = self.system_config["max_file_size_bytes"]

    # ----- helpers -----
    def _session(self, session_id):
        record = sessions.find(session_id) if session_id else None
        if record is None:
            raise FSError("Please login first.")
        return record

    def _resolve(self, username, file_name):
        """Resolve a file name to (owner, file_id): own file first, then others'."""
        validate_file_name(file_name)
        own_id = make_file_id(username, file_name)
        if self.storage.file_exists(username, own_id):
            return username, own_id
        for owner in self.storage.owners():
            file_id = make_file_id(owner, file_name)
            if self.storage.file_exists(owner, file_id):
                return owner, file_id
        raise FSError("File not found.")

    def _authorize(self, record, file_name, action):
        username = record["username"]
        owner, file_id = self._resolve(username, file_name)
        if not check_access(username, owner, file_id, action):
            raise FSError("Permission denied.")
        return owner, file_id

    def _queued(self, record, file_id, operation, action):
        request_id = op_queue.enqueue(file_id, record["client_id"], operation)
        status = "failed"
        try:
            result = action()
            status = "done"
            return result
        finally:
            op_queue.complete(file_id, request_id, status)

    def _write_lock(self, file_id):
        return FileLock(write_lock_file(file_id), os.getpid(), wait=0.0,
                        busy_message=WRITE_BUSY_MESSAGE)

    # ----- session management -----
    def login(self, client_id, username, password):
        users = load_users()
        if username not in users:
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "user does not exist")
            raise FSError("User does not exist.")
        if users[username] != password:
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "incorrect password")
            raise FSError("Incorrect password.")
        record = sessions.register(client_id, username, self.system_config["max_clients"])
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return record["session_id"]

    def logout(self, session_id):
        record = self._session(session_id)
        sessions.unregister(session_id)
        log_event(record["username"], "LOGOUT", "-", "SUCCESS", f"client={record['client_id']}")

    # ----- file operations -----
    def create_file(self, session_id, file_name, permission):
        record = self._session(session_id)
        username = record["username"]
        validate_file_name(file_name)
        level = normalize_permission(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, or private.")
        file_id = make_file_id(username, file_name)
        with self._write_lock(file_id):
            if self.storage.file_exists(username, file_id):
                raise FSError("File already exists.")

            def action():
                self.storage.write_replicas(username, file_id, "")
                set_permission(file_id, level)

            self._queued(record, file_id, "CREATE", action)
        log_event(username, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")

    def read_file(self, session_id, file_name):
        record = self._session(session_id)
        owner, file_id = self._authorize(record, file_name, "read")
        content = self._queued(record, file_id, "READ",
                               lambda: self.storage.read_content(owner, file_id))
        log_event(record["username"], "READ_FILE", file_id, "SUCCESS", f"owner={owner}")
        return content

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File content exceeds the 500KB limit.")
        owner, file_id = self._authorize(record, file_name, "write")
        with self._write_lock(file_id):
            self._queued(record, file_id, "WRITE",
                         lambda: self.storage.write_replicas(owner, file_id, content))
        log_event(record["username"], "WRITE_FILE", file_id, "SUCCESS",
                  f"owner={owner}, size={size}")

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        owner, file_id = self._authorize(record, file_name, "delete")
        with self._write_lock(file_id):
            def action():
                self.storage.delete_replicas(owner, file_id)
                remove_permission(file_id)

            self._queued(record, file_id, "DELETE", action)
        log_event(record["username"], "DELETE_FILE", file_id, "SUCCESS", f"owner={owner}")

    def search_files(self, session_id, keyword):
        record = self._session(session_id)
        username = record["username"]
        needle = (keyword or "").strip().lower()
        if not needle:
            raise FSError("Search keyword is required.")
        results = []
        for file_id, info in sorted(self.storage.list_files().items()):
            if needle not in info["name"].lower():
                continue
            if not check_access(username, info["owner"], file_id, "read"):
                continue
            results.append({
                "file_id": file_id,
                "name": info["name"],
                "owner": info["owner"],
                "locations": info["replicas"],
            })
        log_event(username, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, target_user=None):
        record = self._session(session_id)
        username = record["username"]
        target = target_user or username
        if target not in load_users() and target not in self.storage.owners():
            raise FSError("Unknown user.")
        rows = []
        for file_id, info in sorted(self.storage.list_files().items()):
            if info["owner"] != target:
                continue
            if target != username and not check_access(username, target, file_id, "read"):
                continue
            rows.append({
                "file_id": file_id,
                "name": info["name"],
                "owner": target,
                "permission": get_permission(file_id),
                "size": info["size"],
                "replicas": info["replicas"],
            })
        log_event(username, "LIST_FILES", target, "SUCCESS", f"files={len(rows)}")
        return rows

    # ----- integrity, status, configuration, system management -----
    def integrity(self, session_id):
        record = self._session(session_id)
        reports = []
        for file_id, info in sorted(self.storage.list_files().items()):
            lock_path = write_lock_file(file_id)
            if not try_acquire(lock_path, os.getpid()):
                reports.append({"file_id": file_id, "owner": info["owner"],
                                "status": "BUSY", "replicas": info["replicas"],
                                "detail": "file is being written"})
                continue
            try:
                reports.append(self.storage.integrity_check(info["owner"], file_id))
            finally:
                release(lock_path)
        log_event(record["username"], "INTEGRITY_CHECK", "all", "SUCCESS",
                  f"files={len(reports)}")
        return reports

    def status(self):
        active = sessions.active_sessions()
        distribution = {fid: info["replicas"]
                        for fid, info in sorted(self.storage.list_files().items())}
        return {
            "active_sessions": len(active),
            "max_clients": self.system_config["max_clients"],
            "servers": self.storage.check_health(),
            "distribution": distribution,
        }

    def config(self):
        info = dict(self.system_config)
        info["storage_server_count"] = len(self.storage.server_names)
        return info

    def init(self):
        ensure_directories(self.system_config["storage_servers"])
        ensure_default_configs()
        log_event("system", "INIT_SYSTEM", "-", "SUCCESS")
        return "System initialized."

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/) but keep config/."""
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for entry in os.listdir(base):
                path = os.path.join(base, entry)
                if os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_directories(self.system_config["storage_servers"])
        return "System cleaned up."
