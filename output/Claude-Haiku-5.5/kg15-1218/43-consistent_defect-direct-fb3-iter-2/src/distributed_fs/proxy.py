"""Proxy server: the single entry point used by clients.

It authenticates users, manages sessions, checks permissions, coordinates
locks and queue records, and forwards file operations to the storage cluster.
"""

import os
import re
import shutil
import threading

from distributed_fs import config, logger
from distributed_fs.errors import FSError, PermissionDenied
from distributed_fs.file_lock import FileLock, record_queue_entry
from distributed_fs.permissions import PermissionManager
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster

FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")


class Proxy:
    def __init__(self):
        config.ensure_directories()
        self.system_config = config.load_system_config()
        self.max_file_size = int(self.system_config.get(
            "max_file_size", config.DEFAULT_SYSTEM_CONFIG["max_file_size"]))
        self.sessions = SessionManager(int(self.system_config["max_clients"]))
        self.permissions = PermissionManager()
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self._lock = threading.RLock()

    # ----- helpers -----

    def _require_session(self, session_id):
        info = self.sessions.get(session_id) if session_id else None
        if info is None:
            raise FSError("Not logged in. Please login first.")
        return info

    @staticmethod
    def _validate_name(file_name):
        if not FILE_NAME_PATTERN.match(file_name or ""):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")

    def _resolve(self, user, file_name):
        """Return (file_id, metadata): current user's file first, else another user's."""
        meta = self.storage.load_metadata()
        own_id = f"{user}_{file_name}"
        if own_id in meta:
            return own_id, meta[own_id]
        for file_id in sorted(meta):
            entry = meta[file_id]
            if entry.get("name") == file_name:
                return file_id, entry
        raise FSError("File not found.")

    def _permitted(self, user, file_id, meta, action):
        level = self.permissions.get_level(file_id)
        allowed = PermissionManager.is_allowed(user, meta["owner"], level, action)
        logger.log(user, "PERMISSION_CHECK", file_id, "GRANTED" if allowed else "DENIED",
                   f"operation={action.upper()} permission={level}")
        return allowed

    def _check_permission(self, user, file_id, meta, action):
        if not self._permitted(user, file_id, meta, action):
            raise PermissionDenied("Permission denied.")

    def _update_metadata(self, mutate):
        with FileLock("metadata", wait=5.0,
                      busy_message="Metadata is busy. Please retry later."):
            meta = self.storage.load_metadata()
            result = mutate(meta)
            self.storage.save_metadata(meta)
            return result

    # ----- authentication and sessions -----

    def login(self, username, password):
        """Authenticate and create a session. Returns the session id."""
        with self._lock:
            users = config.load_users()
            info = users.get(username)
            if not isinstance(info, dict) or info.get("password") != password:
                logger.log(username, "LOGIN_FAILED", None, "FAILURE", "invalid username or password")
                raise FSError("Invalid username or password.")
            try:
                client_id, session_id = self.sessions.create(username)
            except FSError as exc:
                logger.log(username, "LOGIN_FAILED", None, "FAILURE", exc.message)
                raise
            logger.log(username, "LOGIN_SUCCESS", client_id, "SUCCESS", f"session={session_id}")
            return session_id

    def logout(self, session_id):
        with self._lock:
            info = self._require_session(session_id)
            self.sessions.remove(session_id)
            logger.log(info["username"], "LOGOUT", info["client_id"], "SUCCESS")
            return info["username"]

    # ----- file operations -----

    def create_file(self, session_id, file_name, permission):
        with self._lock:
            info = self._require_session(session_id)
            user = info["username"]
            self._validate_name(file_name)
            level = PermissionManager.normalize(permission)
            if level is None:
                raise FSError("Invalid permission. Use writable, readonly, private or shared.")
            file_id = f"{user}_{file_name}"
            if file_id in self.storage.load_metadata():
                raise FSError("File already exists.")
            with FileLock(file_id, wait=0.0):
                data = b""
                self.storage.write_content(user, file_id, data)

                def add_entry(meta):
                    meta[file_id] = {
                        "owner": user,
                        "name": file_name,
                        "size": 0,
                        "checksum": StorageCluster.sha256(data),
                        "created": config.now_text(),
                        "modified": config.now_text(),
                    }

                self._update_metadata(add_entry)
                self.permissions.set_level(file_id, level)
            record_queue_entry(file_id, info["client_id"], "CREATE_FILE", user)
            logger.log(user, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")

    def read_file(self, session_id, file_name):
        with self._lock:
            info = self._require_session(session_id)
            user = info["username"]
            file_id, meta = self._resolve(user, file_name)
            self._check_permission(user, file_id, meta, "read")
            data = self.storage.read_content(file_id, meta)
            logger.log(user, "READ_FILE", file_id, "SUCCESS", f"size={len(data)}")
            return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        with self._lock:
            info = self._require_session(session_id)
            user = info["username"]
            if not isinstance(content, str):
                content = str(content)
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise FSError("File exceeds the 500KB size limit.")
            file_id, meta = self._resolve(user, file_name)
            self._check_permission(user, file_id, meta, "write")
            with FileLock(file_id, wait=0.0):
                self.storage.write_content(meta["owner"], file_id, data)
                checksum = StorageCluster.sha256(data)

                def update_entry(all_meta):
                    if file_id not in all_meta:
                        raise FSError("File not found.")
                    all_meta[file_id]["size"] = len(data)
                    all_meta[file_id]["checksum"] = checksum
                    all_meta[file_id]["modified"] = config.now_text()

                self._update_metadata(update_entry)
            record_queue_entry(file_id, info["client_id"], "WRITE_FILE", user)
            logger.log(user, "WRITE_FILE", file_id, "SUCCESS", f"size={len(data)}")

    def delete_file(self, session_id, file_name):
        with self._lock:
            info = self._require_session(session_id)
            user = info["username"]
            file_id, meta = self._resolve(user, file_name)
            self._check_permission(user, file_id, meta, "delete")
            with FileLock(file_id, wait=0.0):
                self.storage.remove_replicas(meta["owner"], file_id)

                def drop_entry(all_meta):
                    all_meta.pop(file_id, None)

                self._update_metadata(drop_entry)
                self.permissions.remove(file_id)
            record_queue_entry(file_id, info["client_id"], "DELETE_FILE", user)
            logger.log(user, "DELETE_FILE", file_id, "SUCCESS")

    def search_files(self, session_id, keyword):
        with self._lock:
            info = self._require_session(session_id)
            user = info["username"]
            needle = str(keyword).lower()
            meta = self.storage.load_metadata()
            results = []
            for file_id in sorted(meta):
                entry = meta[file_id]
                if needle not in str(entry.get("name", "")).lower():
                    continue
                if not self._permitted(user, file_id, entry, "read"):
                    continue
                results.append({
                    "file_id": file_id,
                    "name": entry.get("name"),
                    "owner": entry.get("owner"),
                    "locations": self.storage.locations(file_id, entry.get("owner")),
                })
            logger.log(user, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
            return results

    def list_files(self, session_id, owner=None):
        with self._lock:
            info = self._require_session(session_id)
            user = info["username"]
            target = owner or user
            meta = self.storage.load_metadata()
            results = []
            for file_id in sorted(meta):
                entry = meta[file_id]
                if entry.get("owner") != target:
                    continue
                if not self._permitted(user, file_id, entry, "read"):
                    continue
                results.append({
                    "file_id": file_id,
                    "name": entry.get("name"),
                    "owner": entry.get("owner"),
                    "permission": self.permissions.get_level(file_id),
                    "size": entry.get("size", 0),
                    "locations": self.storage.locations(file_id, entry.get("owner")),
                })
            logger.log(user, "LIST_FILES", target, "SUCCESS", f"files={len(results)}")
            return results

    def integrity_check(self, session_id):
        with self._lock:
            info = self._require_session(session_id)
            user = info["username"]
            meta = self.storage.load_metadata()
            report = []
            for file_id in sorted(meta):
                entry = meta[file_id]
                outcome = self.storage.check_file(file_id, entry)
                report.append({
                    "file_id": file_id,
                    "name": entry.get("name"),
                    "owner": entry.get("owner"),
                    "consistent": outcome["consistent"],
                    "replicas": outcome["replicas"],
                })
                logger.log(user, "INTEGRITY_CHECK", file_id,
                           "CONSISTENT" if outcome["consistent"] else "INCONSISTENT")
            logger.log(user, "INTEGRITY_CHECK", "*", "COMPLETE", f"files={len(report)}")
            return report

    # ----- system management -----

    def system_status(self):
        with self._lock:
            meta = self.storage.load_metadata()
            files = {}
            for file_id in sorted(meta):
                entry = meta[file_id]
                files[file_id] = self.storage.locations(file_id, entry.get("owner"))
            return {
                "sessions": self.sessions.active(),
                "max_clients": self.sessions.max_clients,
                "servers": self.storage.health(),
                "files": files,
            }

    def config_info(self):
        return {
            "storage_servers": len(self.storage.servers),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.system_config.get("operation_timeout", 60)),
        }

    def init_system(self):
        with self._lock:
            config.ensure_directories()
            logger.log("system", "INIT_SYSTEM", None, "SUCCESS")

    def cleanup_system(self):
        with self._lock:
            for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
                _clear_directory(directory)
            config.ensure_directories()
            logger.log("system", "CLEANUP_SYSTEM", None, "SUCCESS")


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for entry in os.listdir(directory):
        path = os.path.join(directory, entry)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            pass
