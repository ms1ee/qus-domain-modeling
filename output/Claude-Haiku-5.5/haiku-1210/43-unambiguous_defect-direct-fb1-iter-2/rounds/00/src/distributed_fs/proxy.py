"""Proxy server: authentication, sessions, permissions, storage coordination and metadata."""
import os
import re
import shutil
import time

from distributed_fs.config import (
    ensure_config_files,
    ensure_directories,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR
from distributed_fs.permissions import LEVELS, PermissionManager, is_allowed
from distributed_fs.session import SessionManager
from distributed_fs.storage import OK_STATES, StorageCluster, sha256_bytes

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
BUSY_MESSAGE = "File is being written by another process, please retry later."


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    """Central coordinator used by every client process."""

    def __init__(self):
        ensure_directories()
        ensure_config_files()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self.permissions = PermissionManager(self.timeout)
        self.storage = StorageCluster(self.system_config)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")

    def _current_user(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        info = self.sessions.get_session(session_id)
        if info is None:
            raise FSError("Session is invalid or expired. Please login again.")
        return info["username"]

    def _optional_user(self, session_id):
        if not session_id:
            return "SYSTEM"
        info = self.sessions.get_session(session_id)
        return info["username"] if info else "SYSTEM"

    def _resolve(self, username, file_name, meta):
        """Map a file name to a file ID: the user's own file first, else another user's file."""
        self._validate_name(file_name)
        own_id = f"{username}_{file_name}"
        if own_id in meta:
            return own_id
        candidates = sorted(
            fid for fid, entry in meta.items() if entry.get("file_name") == file_name
        )
        if not candidates:
            raise FSError("File not found.")
        perms = self.permissions.load()
        for fid in candidates:
            entry = meta[fid]
            if is_allowed(username, entry["owner"], perms.get(fid, "private"), "read"):
                return fid
        return candidates[0]

    def _run(self, username, operation, target, action, queued=True):
        """Run an operation, record it in the queue (optional) and in the operation log."""
        queue = OperationQueue.create(username, operation, target) if queued else None
        try:
            result = action()
        except Exception as exc:
            message = str(exc) if isinstance(exc, FSError) else f"Internal error: {exc}"
            if queue is not None:
                queue.finish("failed", message)
            log_operation(username, operation, target, "FAILED", message)
            if isinstance(exc, FSError):
                raise
            raise FSError(message) from exc
        if queue is not None:
            queue.finish("completed")
        log_operation(username, operation, target, "SUCCESS")
        return result

    def _sync_replicas(self, file_id, entry, states):
        present = [server for server in self.storage.servers if states.get(server) in OK_STATES]
        if present == entry.get("replicas"):
            return

        def mutate(meta):
            if file_id in meta:
                meta[file_id]["replicas"] = present

        self.storage.update_metadata(mutate)

    def _read_content(self, file_id, entry):
        states, data = self.storage.repair(file_id, entry)
        self._sync_replicas(file_id, entry, states)
        if data is None:
            raise FSError("File content unavailable: no healthy replica.")
        return data.decode("utf-8", errors="replace")

    # ------------------------------------------------------------ session api
    def login(self, username, password):
        users = load_users()
        user = users.get(username)
        if not isinstance(user, dict) or user.get("password") != password:
            log_operation(username or "-", "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        session_id = self.sessions.create_session(username)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username = self._current_user(session_id)
        self.sessions.remove_session(session_id)
        log_operation(username, "LOGOUT", "-", "SUCCESS")

    # -------------------------------------------------------------- file api
    def create_file(self, session_id, file_name, permission):
        username = self._current_user(session_id)

        def action():
            self._validate_name(file_name)
            if permission not in LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            file_id = f"{username}_{file_name}"
            now = _now()

            def mutate(meta):
                if file_id in meta:
                    raise FSError("File already exists.")
                written = self.storage.write_replicas(username, file_id, b"")
                if not written:
                    raise FSError("No storage server is available.")
                meta[file_id] = {
                    "file_id": file_id,
                    "file_name": file_name,
                    "owner": username,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": sha256_bytes(b""),
                    "replicas": written,
                }

            self.storage.update_metadata(mutate)
            self.permissions.set_level(file_id, permission)
            return "File created successfully."

        return self._run(username, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        username = self._current_user(session_id)

        def action():
            meta = self.storage.load_metadata()
            file_id = self._resolve(username, file_name, meta)
            entry = meta[file_id]
            self.permissions.check(username, file_id, entry["owner"], "read")
            return self._read_content(file_id, entry)

        return self._run(username, "READ_FILE", file_name, action, queued=False)

    def write_file(self, session_id, file_name, content):
        username = self._current_user(session_id)
        data = content.encode("utf-8")

        def action():
            if len(data) > self.max_file_size:
                raise FSError("File exceeds the 500KB size limit.")
            meta = self.storage.load_metadata()
            file_id = self._resolve(username, file_name, meta)
            entry = meta[file_id]
            self.permissions.check(username, file_id, entry["owner"], "write")
            lock = FileLock("file_" + file_id, username, self.timeout)
            if not lock.acquire(wait=0.0):
                raise FSError(BUSY_MESSAGE)
            try:
                written = self.storage.write_replicas(entry["owner"], file_id, data)
                if not written:
                    raise FSError("No storage server is available.")
                checksum = sha256_bytes(data)
                size = len(data)
                now = _now()

                def mutate(m):
                    if file_id not in m:
                        raise FSError("File not found.")
                    m[file_id].update(
                        {"size": size, "checksum": checksum, "replicas": written, "modified": now}
                    )

                self.storage.update_metadata(mutate)
            finally:
                lock.release()
            return "File written successfully."

        return self._run(username, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        username = self._current_user(session_id)

        def action():
            meta = self.storage.load_metadata()
            file_id = self._resolve(username, file_name, meta)
            entry = meta[file_id]
            self.permissions.check(username, file_id, entry["owner"], "delete")
            lock = FileLock("file_" + file_id, username, self.timeout)
            if not lock.acquire(wait=0.0):
                raise FSError(BUSY_MESSAGE)
            try:
                self.storage.remove_replicas(entry["owner"], file_id)
                self.storage.update_metadata(lambda m: m.pop(file_id, None))
                self.permissions.remove(file_id)
            finally:
                lock.release()
            return "File deleted successfully."

        return self._run(username, "DELETE_FILE", file_name, action)

    def search_files(self, session_id, keyword):
        username = self._current_user(session_id)
        text = (keyword or "").strip().lower()
        if not text:
            raise FSError("Search keyword must not be empty.")
        meta = self.storage.load_metadata()
        perms = self.permissions.load()
        results = []
        for file_id in sorted(meta):
            entry = meta[file_id]
            if text not in str(entry.get("file_name", "")).lower():
                continue
            level = perms.get(file_id, "private")
            if not is_allowed(username, entry["owner"], level, "read"):
                continue
            locations = {
                server: self.storage.presence(server, entry["owner"], file_id)
                for server in self.storage.servers
            }
            results.append(
                {
                    "file_id": file_id,
                    "file_name": entry["file_name"],
                    "owner": entry["owner"],
                    "permission": level,
                    "locations": locations,
                }
            )
        log_operation(username, "SEARCH_FILES", text, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        username = self._current_user(session_id)
        target = owner or username
        if target not in load_users():
            raise FSError(f"Unknown user: {target}")
        meta = self.storage.load_metadata()
        perms = self.permissions.load()
        results = []
        for file_id in sorted(meta):
            entry = meta[file_id]
            if entry["owner"] != target:
                continue
            level = perms.get(file_id, "private")
            if not is_allowed(username, target, level, "read"):
                continue
            distribution = {
                server: self.storage.presence(server, target, file_id)
                for server in self.storage.servers
            }
            results.append(
                {
                    "file_id": file_id,
                    "file_name": entry["file_name"],
                    "owner": target,
                    "permission": level,
                    "size": entry.get("size", 0),
                    "created": entry.get("created", "-"),
                    "distribution": distribution,
                }
            )
        log_operation(username, "LIST_FILES", target, "SUCCESS", f"files={len(results)}")
        return results

    # ----------------------------------------------------- integrity / status
    def integrity_check(self, session_id=None):
        user = self._optional_user(session_id)
        meta = self.storage.load_metadata()
        report = []
        for file_id in sorted(meta):
            entry = meta[file_id]
            states, data = self.storage.repair(file_id, entry)
            self._sync_replicas(file_id, entry, states)
            valid = sum(1 for server in self.storage.servers if states.get(server) in OK_STATES)
            if data is None:
                status = "UNRECOVERABLE"
            elif valid == len(self.storage.servers):
                status = "CONSISTENT"
            else:
                status = "DEGRADED"
            report.append(
                {"file_id": file_id, "owner": entry["owner"], "states": states, "status": status}
            )
            log_operation(user, "INTEGRITY_CHECK", file_id, status)
        return report

    def system_status(self, session_id=None):
        clients = self.sessions.list_sessions()
        servers = {}
        for server in self.storage.servers:
            servers[server] = {
                "healthy": self.storage.is_healthy(server),
                "path": self.storage.server_dir(server),
                "files": self.storage.count_files(server),
            }
        meta = self.storage.load_metadata()
        files = [
            {
                "file_id": fid,
                "owner": entry["owner"],
                "replicas": list(entry.get("replicas", [])),
            }
            for fid, entry in sorted(meta.items())
        ]
        return {
            "clients": clients,
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "files": files,
        }

    def get_config(self):
        cfg = self.system_config
        return {
            "storage_server_count": len(cfg["storage_servers"]),
            "max_clients": cfg["max_clients"],
            "cache_size": cfg["cache_size"],
            "operation_timeout": cfg["operation_timeout"],
        }

    # ------------------------------------------------------------ management
    def init_system(self):
        ensure_directories()
        ensure_config_files()
        log_operation("SYSTEM", "INIT_SYSTEM", "-", "SUCCESS")
        return "System initialized."

    def cleanup_system(self):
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
        log_operation("SYSTEM", "CLEANUP", "-", "SUCCESS", "user data removed")
        return "System cleaned up."
