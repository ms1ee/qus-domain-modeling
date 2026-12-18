"""Proxy server: authentication, sessions, permissions, locking and storage coordination."""

import os
import shutil
import time

from .config import (
    authenticate,
    ensure_config_files,
    load_permissions,
    load_system_config,
    save_permissions,
)
from .errors import FSError
from .filelock import FileLock
from .logger import log_operation
from .operation_queue import OperationQueue
from .paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    STORAGE_SERVERS,
    ensure_base_layout,
    file_lock_path,
)
from .session import SessionManager
from .storage import StorageManager

MAX_FILE_NAME_LENGTH = 128
FORBIDDEN_NAME_CHARS = set('/\\:*?"<>|')


def validate_file_name(file_name):
    if not file_name or file_name in (".", "..") or file_name.startswith("."):
        raise FSError("Invalid file name.")
    if len(file_name) > MAX_FILE_NAME_LENGTH:
        raise FSError("Invalid file name.")
    for ch in file_name:
        if ch in FORBIDDEN_NAME_CHARS or ord(ch) < 32:
            raise FSError("Invalid file name.")
    return file_name


class Proxy:
    def __init__(self):
        ensure_base_layout()
        ensure_config_files()
        self.system_config = load_system_config()
        self.operation_timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))
        self.storage = StorageManager(self.operation_timeout)
        self.sessions = SessionManager(self.system_config.get("max_clients", 3), self.operation_timeout)
        self.queue = OperationQueue()

    # ----- helpers -----
    def _session_info(self, session_id):
        info = self.sessions.get(session_id) if session_id else None
        if info is None:
            raise FSError("Please login first.")
        return info

    def _user(self, session_id):
        return self._session_info(session_id)["username"]

    @staticmethod
    def _resolve(username, file_name, metadata):
        own_id = f"{username}_{file_name}"
        if own_id in metadata and metadata[own_id].get("owner") == username:
            return own_id
        for file_id in sorted(metadata):
            if metadata[file_id].get("name") == file_name:
                return file_id
        return None

    @staticmethod
    def _is_allowed(username, owner, level, operation):
        if username == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return operation in ("read", "write")
        if level == "readonly":
            return operation == "read"
        return False  # private: owner only

    def _permission_of(self, file_id):
        return load_permissions().get(file_id, "private")

    def _verify(self, username, file_id, owner, operation):
        level = self._permission_of(file_id)
        granted = self._is_allowed(username, owner, level, operation)
        log_operation(
            username,
            "PERMISSION_CHECK",
            file_id,
            "GRANTED" if granted else "DENIED",
            f"operation={operation} permission={level}",
        )
        if not granted:
            raise FSError("Permission denied.")

    def _locate(self, username, file_name, operation):
        metadata = self.storage.load_metadata()
        file_id = self._resolve(username, file_name, metadata)
        if file_id is None:
            raise FSError("File not found.")
        owner = metadata[file_id].get("owner", "")
        self._verify(username, file_id, owner, operation)
        return file_id, metadata

    # ----- sessions -----
    def login(self, username, password):
        if not authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", None, "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.login(username, str(os.getpid()))
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", None, "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS", f"session={session_id[:8]}")
        return session_id

    def logout(self, session_id):
        username = self.sessions.logout(session_id)
        if username is None:
            raise FSError("Not logged in.")
        log_operation(username, "LOGOUT", None, "SUCCESS")
        return username

    # ----- file operations -----
    def check_access(self, session_id, file_name, operation="read"):
        username = self._user(session_id)
        file_id, metadata = self._locate(username, file_name, operation)
        entry = metadata[file_id]
        return {
            "file_id": file_id,
            "name": entry.get("name", file_name),
            "owner": entry.get("owner", ""),
            "permission": self._permission_of(file_id),
            "size": int(entry.get("size", 0)),
            "modified": entry.get("modified", 0),
            "replicas": list(entry.get("replicas", [])),
        }

    def create_file(self, session_id, file_name, permission):
        username = self._user(session_id)
        validate_file_name(file_name)
        level = (permission or "").lower()
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission level. Use full, writable, readonly or private.")
        file_id = f"{username}_{file_name}"
        try:
            with self.storage.catalog_lock():
                metadata = self.storage.load_metadata()
                if file_id in metadata:
                    raise FSError("File already exists.")
                written = self.storage.write_replicas(username, file_id, b"")
                metadata[file_id] = {
                    "owner": username,
                    "name": file_name,
                    "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "modified": time.time(),
                    "size": 0,
                    "replicas": written,
                }
                self.storage.save_metadata(metadata)
                perms = load_permissions()
                perms[file_id] = level
                save_permissions(perms)
        except FSError as exc:
            log_operation(username, "CREATE_FILE", file_id, "FAILURE", str(exc))
            raise
        log_operation(username, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")

    def read_file(self, session_id, file_name):
        username = self._user(session_id)
        try:
            file_id, metadata = self._locate(username, file_name, "read")
            entry = metadata[file_id]
            text, repaired = self.storage.read_replicas(
                entry.get("owner", ""), file_id, int(entry.get("size", -1))
            )
        except FSError as exc:
            log_operation(username, "READ_FILE", file_name, "FAILURE", str(exc))
            raise
        if repaired:
            detail = "recovered replicas on: " + ",".join(repaired)
        else:
            detail = "served from storage"
        log_operation(username, "READ_FILE", file_id, "SUCCESS", detail)
        return text

    def write_file(self, session_id, file_name, content):
        username = self._user(session_id)
        info = self._session_info(session_id)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the maximum size of 500KB.")
        try:
            file_id, metadata = self._locate(username, file_name, "write")
        except FSError as exc:
            log_operation(username, "WRITE_FILE", file_name, "FAILURE", str(exc))
            raise
        owner = metadata[file_id].get("owner", "")

        queue_path = self.queue.enqueue(info.get("client_id", "0"), username, "WRITE_FILE", file_id)
        lock = FileLock(file_lock_path(file_id), stale_after=self.operation_timeout)
        if not lock.acquire(wait=0.0):
            self.queue.update(queue_path, "rejected")
            log_operation(username, "WRITE_FILE", file_id, "FAILURE", "locked by another process")
            raise FSError("File is being written by another process, please retry later.")
        try:
            written = self.storage.write_replicas(owner, file_id, data)
            with self.storage.catalog_lock():
                current = self.storage.load_metadata()
                if file_id not in current:
                    raise FSError("File not found.")
                modified = time.time()
                current[file_id]["size"] = len(data)
                current[file_id]["modified"] = modified
                current[file_id]["replicas"] = written
                self.storage.save_metadata(current)
        except FSError as exc:
            self.queue.update(queue_path, "failed")
            log_operation(username, "WRITE_FILE", file_id, "FAILURE", str(exc))
            raise
        finally:
            lock.release()
        self.queue.update(queue_path, "done")
        log_operation(username, "WRITE_FILE", file_id, "SUCCESS",
                      f"size={len(data)} replicas={','.join(written)}")
        return modified

    def delete_file(self, session_id, file_name):
        username = self._user(session_id)
        try:
            file_id, metadata = self._locate(username, file_name, "delete")
        except FSError as exc:
            log_operation(username, "DELETE_FILE", file_name, "FAILURE", str(exc))
            raise
        owner = metadata[file_id].get("owner", "")
        lock = FileLock(file_lock_path(file_id), stale_after=self.operation_timeout)
        if not lock.acquire(wait=0.0):
            log_operation(username, "DELETE_FILE", file_id, "FAILURE", "locked by another process")
            raise FSError("File is being written by another process, please retry later.")
        try:
            with self.storage.catalog_lock():
                current = self.storage.load_metadata()
                if file_id not in current:
                    raise FSError("File not found.")
                current.pop(file_id, None)
                self.storage.save_metadata(current)
                perms = load_permissions()
                perms.pop(file_id, None)
                save_permissions(perms)
            self.storage.delete_replicas(owner, file_id)
        except FSError as exc:
            log_operation(username, "DELETE_FILE", file_id, "FAILURE", str(exc))
            raise
        finally:
            lock.release()
        log_operation(username, "DELETE_FILE", file_id, "SUCCESS")

    def search(self, session_id, keyword):
        username = self._user(session_id)
        keyword = (keyword or "").strip().lower()
        if not keyword:
            raise FSError("Please provide a keyword.")
        metadata = self.storage.load_metadata()
        locations = self.storage.scan_locations()
        results = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            name = entry.get("name", "")
            if keyword not in name.lower():
                continue
            level = self._permission_of(file_id)
            if not self._is_allowed(username, entry.get("owner", ""), level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "name": name,
                "owner": entry.get("owner", ""),
                "permission": level,
                "locations": locations.get(file_id, []),
            })
        log_operation(username, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner_name=None):
        username = self._user(session_id)
        target = (owner_name or username).strip()
        metadata = self.storage.load_metadata()
        rows = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            if entry.get("owner") != target:
                continue
            level = self._permission_of(file_id)
            if not self._is_allowed(username, target, level, "read"):
                continue
            rows.append({
                "file_id": file_id,
                "name": entry.get("name", ""),
                "owner": target,
                "permission": level,
                "size": int(entry.get("size", 0)),
                "distribution": self.storage.replica_presence(target, file_id),
            })
        log_operation(username, "LIST_FILES", target, "SUCCESS", f"count={len(rows)}")
        return rows

    # ----- system management -----
    def status(self):
        metadata = self.storage.load_metadata()
        distribution = {s: 0 for s in STORAGE_SERVERS}
        for file_id, entry in metadata.items():
            presence = self.storage.replica_presence(entry.get("owner", ""), file_id)
            for server, state in presence.items():
                if state == "OK":
                    distribution[server] += 1
        return {
            "clients": self.sessions.active_sessions(),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.health_map(),
            "file_count": len(metadata),
            "distribution": distribution,
        }

    def integrity_check(self):
        reports = self.storage.integrity_check()
        bad = sum(1 for r in reports if r["result"] not in ("CONSISTENT", "RECOVERED"))
        log_operation("system", "INTEGRITY_CHECK", None, "SUCCESS",
                      f"files={len(reports)} problems={bad}")
        return reports

    def config_info(self):
        return {
            "storage_servers": len(STORAGE_SERVERS),
            "max_clients": self.sessions.max_clients,
            "cache_size": self.system_config.get("cache_size"),
            "operation_timeout": self.system_config.get("operation_timeout"),
        }

    def init_system(self):
        ensure_base_layout()
        ensure_config_files()
        log_operation("system", "SYSTEM_INIT", None, "SUCCESS")

    @staticmethod
    def _wipe_dir(path):
        if not os.path.isdir(path):
            return
        for name in os.listdir(path):
            full = os.path.join(path, name)
            try:
                if os.path.isdir(full) and not os.path.islink(full):
                    shutil.rmtree(full, ignore_errors=True)
                else:
                    os.remove(full)
            except OSError:
                pass

    def cleanup_system(self):
        self._wipe_dir(SERVERS_DIR)
        self._wipe_dir(CLIENTS_DIR)
        self._wipe_dir(LOGS_DIR)
        ensure_base_layout()
        ensure_config_files()
        log_operation("system", "SYSTEM_CLEANUP", None, "SUCCESS")
