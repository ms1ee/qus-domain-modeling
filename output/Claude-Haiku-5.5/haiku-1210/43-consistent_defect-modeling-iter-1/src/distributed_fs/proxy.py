"""Proxy server: authentication, sessions, permission checks, locking and coordination."""
import os
import shutil
from datetime import datetime

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    TEMP_DIR,
    FSError,
    ensure_directories,
    load_system_config,
    load_users,
)
from distributed_fs.file_lock import FileLock
from distributed_fs.logger import log_event
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.permissions import is_allowed, normalize_permission
from distributed_fs.session import SessionManager
from distributed_fs.storage import MetadataStore, StorageCluster

import re

FILE_NAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,100}")


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _validate_file_name(file_name):
    if not FILE_NAME_PATTERN.fullmatch(file_name) or file_name in (".", ".."):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")


class Proxy:
    def __init__(self):
        ensure_directories()
        self.system_config = load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionManager(int(self.system_config["max_clients"]), timeout=self.timeout)
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.metadata = MetadataStore(timeout=self.timeout)

    # ------------------------------------------------------------------ helpers
    def _session_info(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise FSError("Not logged in. Please login first.")
        return info

    def _check(self, username, owner, permission, operation, target):
        allowed = is_allowed(username, owner, permission, operation)
        log_event(username, f"PERMISSION_CHECK:{operation.upper()}", target,
                  "GRANTED" if allowed else "DENIED", permission)
        if not allowed:
            raise FSError("Permission denied.")

    def _find_file(self, username, file_name):
        files = self.metadata.all()
        own_id = f"{username}_{file_name}"
        if own_id in files:
            return own_id, files[own_id]
        for file_id in sorted(files):
            record = files[file_id]
            if record.get("file_name") == file_name:
                return file_id, record
        return None, None

    def _lock_file(self, file_id):
        lock = FileLock(os.path.join(TEMP_DIR, f"{file_id}.lock"), self.timeout)
        if not lock.acquire(f"pid={os.getpid()}"):
            raise FSError("File is being written by another process. Please retry later.")
        return lock

    def _run_locked(self, file_id, info, operation, action):
        """Run a mutating operation under the file lock while recording it in the queue."""
        lock = self._lock_file(file_id)
        try:
            queue = OperationQueue(file_id)
            index = queue.add(info["client_id"], operation)
            try:
                result = action()
            except Exception:
                queue.update(index, "failed")
                raise
            queue.update(index, "done")
            return result
        finally:
            lock.release()

    # ------------------------------------------------------------ user sessions
    def login(self, username, password):
        """Authenticate and create a session. Returns (session_id, client_id)."""
        users = load_users()
        if username not in users:
            log_event(username, "LOGIN_FAILED", "-", "USER_NOT_FOUND")
            raise FSError("User does not exist.")
        if str(users[username]) != password:
            log_event(username, "LOGIN_FAILED", "-", "INCORRECT_PASSWORD")
            raise FSError("Incorrect password.")
        result = self.sessions.create(username)
        if result is None:
            log_event(username, "LOGIN_FAILED", "-", "MAX_CLIENTS_REACHED")
            raise FSError("Maximum number of clients reached.")
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return result

    def logout(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise FSError("Not logged in.")
        self.sessions.remove(session_id)
        log_event(info["username"], "LOGOUT", "-", "SUCCESS")

    # --------------------------------------------------------- file operations
    def create_file(self, session_id, file_name, permission):
        info = self._session_info(session_id)
        user = info["username"]
        _validate_file_name(file_name)
        perm = normalize_permission(permission)
        file_id = f"{user}_{file_name}"

        def action():
            if self.metadata.get(file_id) is not None:
                raise FSError("File already exists.")
            replicas = self.storage.write_replicas(user, file_id, "")
            now = _now()
            record = {
                "file_name": file_name,
                "owner": user,
                "permission": perm,
                "size": 0,
                "created": now,
                "modified": now,
                "replicas": replicas,
            }
            self.metadata.modify(lambda files: files.__setitem__(file_id, record))

        self._run_locked(file_id, info, "create", action)
        log_event(user, "CREATE_FILE", file_name, "SUCCESS", perm)
        return "File created successfully."

    def read_file(self, session_id, file_name):
        info = self._session_info(session_id)
        user = info["username"]
        _validate_file_name(file_name)
        file_id, record = self._find_file(user, file_name)
        if record is None:
            raise FSError("File not found.")
        owner = record["owner"]
        self._check(user, owner, record["permission"], "read", file_name)

        content, present, recovered = self.storage.read_content(owner, file_id)
        if recovered:
            log_event(user, "RECOVER_REPLICA", file_name, "RECOVERED:" + ",".join(recovered))

            def mutate(files):
                if file_id in files:
                    files[file_id]["replicas"] = present
            self.metadata.modify(mutate)
        log_event(user, "READ_FILE", file_name, "SUCCESS", record["permission"])
        return content

    def write_file(self, session_id, file_name, content):
        info = self._session_info(session_id)
        user = info["username"]
        _validate_file_name(file_name)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError(f"File exceeds the size limit of {self.max_file_size // 1024}KB.")
        file_id, record = self._find_file(user, file_name)
        if record is None:
            raise FSError("File not found.")
        owner = record["owner"]
        self._check(user, owner, record["permission"], "write", file_name)

        def action():
            current = self.metadata.get(file_id)
            if current is None:
                raise FSError("File not found.")
            replicas = self.storage.write_replicas(owner, file_id, content)
            now = _now()

            def mutate(files):
                if file_id in files:
                    files[file_id].update(size=size, modified=now, replicas=replicas)
            self.metadata.modify(mutate)

        self._run_locked(file_id, info, "write", action)
        log_event(user, "WRITE_FILE", file_name, "SUCCESS", record["permission"])
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        info = self._session_info(session_id)
        user = info["username"]
        _validate_file_name(file_name)
        file_id, record = self._find_file(user, file_name)
        if record is None:
            raise FSError("File not found.")
        owner = record["owner"]
        self._check(user, owner, record["permission"], "delete", file_name)

        def action():
            if self.metadata.get(file_id) is None:
                raise FSError("File not found.")
            self.storage.delete_replicas(owner, file_id)
            self.metadata.modify(lambda files: files.pop(file_id, None))

        self._run_locked(file_id, info, "delete", action)
        log_event(user, "DELETE_FILE", file_name, "SUCCESS", record["permission"])
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        info = self._session_info(session_id)
        user = info["username"]
        if not keyword:
            raise FSError("Usage: search <keyword>")
        locations = self.storage.find_locations()
        files = self.metadata.all()
        results = []
        for file_id in sorted(files):
            record = files[file_id]
            if keyword.lower() not in record["file_name"].lower():
                continue
            if not is_allowed(user, record["owner"], record["permission"], "search"):
                continue
            servers = ", ".join(locations.get(file_id, [])) or "none"
            results.append(
                f"{record['file_name']} | owner: {record['owner']} | "
                f"permission: {record['permission']} | servers: {servers}"
            )
        log_event(user, "SEARCH", keyword, f"{len(results)} match(es)")
        return results

    def list_files(self, session_id, owner=None):
        info = self._session_info(session_id)
        user = info["username"]
        target = owner or user
        if target != user and target not in load_users():
            raise FSError("User not found.")
        files = self.metadata.all()
        lines = []
        for file_id in sorted(files):
            record = files[file_id]
            if record["owner"] != target:
                continue
            if not is_allowed(user, record["owner"], record["permission"], "list"):
                continue
            distribution = self.storage.distribution(record["owner"], file_id)
            lines.append(
                f"{record['file_name']}  permission={record['permission']}  "
                f"size={record['size']} bytes  distribution=[{distribution}]"
            )
        log_event(user, "LIST_FILES", target, f"{len(lines)} file(s)")
        return lines

    def integrity_check(self, session_id):
        info = self._session_info(session_id)
        user = info["username"]
        files = self.metadata.all()
        if not files:
            return ["No files to check."]
        lines = []
        issues = 0
        for file_id in sorted(files):
            record = files[file_id]
            results = self.storage.check_replicas(record["owner"], file_id, record["size"])
            consistent = all(status == "OK" for _, status in results)
            if not consistent:
                issues += 1
            status_text = "CONSISTENT" if consistent else "INCONSISTENT"
            detail = ", ".join(f"{sid}={status}" for sid, status in results)
            lines.append(f"{file_id}: {status_text} [{detail}]")
        lines.append(f"Checked {len(files)} file(s), {issues} with issues.")
        log_event(user, "INTEGRITY_CHECK", "-", f"{issues} issue(s)")
        return lines

    # ------------------------------------------------------------ system views
    def status(self):
        sessions = self.sessions.active()
        lines = [f"Active Sessions: {len(sessions)} / {self.system_config['max_clients']}"]
        for info in sessions:
            lines.append(f"  client{info['client_id']}: {info['username']} ({info['login_status']})")
        lines.append("Storage servers:")
        for server in self.storage.servers:
            lines.append(f"  {server.server_id}: {server.health_status()} ({server.directory})")
        lines.append("File distribution (replicas per server):")
        for server_id, count in self.storage.file_counts().items():
            lines.append(f"  {server_id}: {count}")
        return lines

    def config_lines(self):
        cfg = self.system_config
        return [
            f"Storage server count: {len(cfg['storage_servers'])}",
            f"Maximum clients: {cfg['max_clients']}",
            f"Cache capacity limit: {cfg['cache_size']} files per client",
            f"Operation timeout threshold: {cfg['operation_timeout']} seconds",
        ]

    def init_system(self):
        ensure_directories()
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_directories()
        return "System cleaned up."
