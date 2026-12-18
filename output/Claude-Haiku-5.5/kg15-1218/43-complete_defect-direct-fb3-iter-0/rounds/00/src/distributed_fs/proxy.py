"""Proxy server: authentication, permissions, locking, metadata and storage."""

import os
import re
import shutil
import time

from distributed_fs import config, logger
from distributed_fs.auth import SessionManager, UserManager
from distributed_fs.errors import FSError, PermissionDenied
from distributed_fs.locks import FileLock, OperationQueue
from distributed_fs.permissions import PermissionManager
from distributed_fs.storage import StorageManager, sha256_text

BUSY_MESSAGE = "File is being written by another process. Please retry later."
_INVALID_NAME_CHARS = re.compile(r'[/\\:*?"<>|\x00-\x1f]')


def _validate_name(name):
    if (
        not name
        or name in (".", "..")
        or len(name) > 128
        or _INVALID_NAME_CHARS.search(name)
    ):
        raise FSError("Invalid file name.")


class Proxy:
    def __init__(self):
        config.ensure_directories()
        config.ensure_config_files()
        self.system_config = config.load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.users = UserManager()
        self.sessions = SessionManager(self.timeout)
        self.permissions = PermissionManager()
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.operations = OperationQueue()

    # ------------------------------------------------------------------ helpers
    def _meta_lock(self):
        return FileLock("metadata", self.timeout, wait=2.0, busy_message=BUSY_MESSAGE)

    def _file_lock(self, file_id):
        return FileLock("write_" + file_id, self.timeout, wait=0.0, busy_message=BUSY_MESSAGE)

    @staticmethod
    def _load_meta():
        data = config.read_json(config.METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _save_meta(meta):
        config.write_json(config.METADATA_FILE, meta)

    def _require_session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    @staticmethod
    def _resolve(user, file_name, meta):
        own_id = "{}_{}".format(user, file_name)
        if own_id in meta:
            return own_id
        matches = sorted(fid for fid, info in meta.items() if info.get("name") == file_name)
        if matches:
            return matches[0]
        raise FSError("File not found.")

    def _authorize(self, user, owner, file_id, operation):
        if not self.permissions.check(user, owner, file_id, operation):
            raise PermissionDenied()

    def _tracked(self, session, operation, target, func, details=""):
        user = session["username"]
        queue_path = self.operations.submit(session["client_id"], operation, target)
        try:
            result = func()
        except FSError as exc:
            self.operations.complete(queue_path, "failed")
            logger.log(user, operation, target, "FAILURE", str(exc))
            raise
        self.operations.complete(queue_path, "done")
        logger.log(user, operation, target, "SUCCESS", details)
        return result

    def _describe(self, file_id, info, level):
        return {
            "file_id": file_id,
            "name": info.get("name"),
            "owner": info.get("owner"),
            "permission": level,
            "size": info.get("size", 0),
            "replicas": self.storage.replica_status(
                info.get("owner"), file_id, info.get("sha256")
            ),
        }

    # ------------------------------------------------------------ sessions
    def login(self, username, password):
        result = self.users.lookup(username, password)
        if result == "unknown_user":
            logger.log(username, "LOGIN_FAILED", None, "FAILURE", "unknown user")
            raise FSError("Login failed: unknown user.")
        if result == "wrong_password":
            logger.log(username, "LOGIN_FAILED", None, "FAILURE", "wrong password")
            raise FSError("Login failed: incorrect password.")
        try:
            session_id = self.sessions.create(username, self.max_clients)
        except FSError as exc:
            logger.log(username, "LOGIN_FAILED", None, "FAILURE", str(exc))
            raise
        logger.log(username, "LOGIN_SUCCESS", None, "SUCCESS", "session={}".format(session_id))
        return session_id

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.end(session_id)
        logger.log(session["username"], "LOGOUT", None, "SUCCESS")

    # --------------------------------------------------------- file operations
    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        _validate_name(file_name)
        if permission not in config.PERMISSION_LEVELS:
            raise FSError("Invalid permission. Choose from: full, writable, readonly, private.")
        file_id = "{}_{}".format(user, file_name)

        def operation():
            with self._meta_lock():
                meta = self._load_meta()
                if file_id in meta:
                    raise FSError("File already exists.")
                self.storage.write(user, file_id, "")
                meta[file_id] = {
                    "owner": user,
                    "name": file_name,
                    "created": time.time(),
                    "modified": time.time(),
                    "size": 0,
                    "sha256": sha256_text(""),
                    "replicas": list(config.SERVER_NAMES),
                }
                self._save_meta(meta)
                self.permissions.set_level(file_id, permission)
            return file_id

        return self._tracked(session, "CREATE_FILE", file_id, operation,
                             "permission={}".format(permission))

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        meta = self._load_meta()
        file_id = self._resolve(user, file_name, meta)
        info = meta[file_id]
        owner = info["owner"]
        self._authorize(user, owner, file_id, "read")
        expected = info.get("sha256")
        content = self.storage.read(owner, file_id, expected)
        if content is None:
            logger.log(user, "READ_FILE", file_id, "FAILURE", "no intact replica")
            raise FSError("File unavailable: no intact replica found.")
        statuses = self.storage.replica_status(owner, file_id, expected)
        if any(st != "ok" and st != "unavailable" for st in statuses.values()):
            try:
                with self._file_lock(file_id):
                    self.storage.recover(owner, file_id, expected)
            except FSError:
                pass
        logger.log(user, "READ_FILE", file_id, "SUCCESS")
        return content

    def check_read_access(self, session_id, file_name):
        """Verify that the current user may read ``file_name``; returns its file id."""
        session = self._require_session(session_id)
        user = session["username"]
        meta = self._load_meta()
        file_id = self._resolve(user, file_name, meta)
        self._authorize(user, meta[file_id]["owner"], file_id, "read")
        return file_id

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the maximum size of {} KB.".format(self.max_file_size // 1024))
        meta = self._load_meta()
        file_id = self._resolve(user, file_name, meta)
        owner = meta[file_id]["owner"]
        self._authorize(user, owner, file_id, "write")

        def operation():
            with self._file_lock(file_id):
                with self._meta_lock():
                    current = self._load_meta()
                    if file_id not in current:
                        raise FSError("File not found.")
                    self.storage.write(owner, file_id, content)
                    info = current[file_id]
                    info["size"] = size
                    info["sha256"] = sha256_text(content)
                    info["modified"] = time.time()
                    self._save_meta(current)
            return size

        return self._tracked(session, "WRITE_FILE", file_id, operation,
                             "size={}".format(size))

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        meta = self._load_meta()
        file_id = self._resolve(user, file_name, meta)
        owner = meta[file_id]["owner"]
        if not self.permissions.check(user, owner, file_id, "delete"):
            raise PermissionDenied()

        def operation():
            with self._file_lock(file_id):
                with self._meta_lock():
                    current = self._load_meta()
                    if file_id not in current:
                        raise FSError("File not found.")
                    self.storage.delete(owner, file_id)
                    del current[file_id]
                    self._save_meta(current)
                    self.permissions.remove(file_id)
            return file_id

        self._tracked(session, "DELETE_FILE", file_id, operation)

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        needle = keyword.lower()
        meta = self._load_meta()
        results = []
        for file_id in sorted(meta):
            info = meta[file_id]
            if needle not in str(info.get("name", "")).lower():
                continue
            level = self.permissions.get_level(file_id) or "private"
            if not PermissionManager.is_allowed(user, info["owner"], level, "read"):
                continue
            results.append(self._describe(file_id, info, level))
        logger.log(user, "SEARCH", keyword, "SUCCESS", "matches={}".format(len(results)))
        return results

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        user = session["username"]
        owner = owner or user
        meta = self._load_meta()
        entries = []
        for file_id in sorted(meta):
            info = meta[file_id]
            if info.get("owner") != owner:
                continue
            level = self.permissions.get_level(file_id) or "private"
            if owner != user and not PermissionManager.is_allowed(user, owner, level, "read"):
                continue
            entries.append(self._describe(file_id, info, level))
        logger.log(user, "LIST_FILES", owner, "SUCCESS", "files={}".format(len(entries)))
        return entries

    # ------------------------------------------------------- system functions
    def integrity_check(self):
        meta = self._load_meta()
        reports = []
        for file_id in sorted(meta):
            info = meta[file_id]
            owner = info["owner"]
            expected = info.get("sha256")
            statuses = self.storage.replica_status(owner, file_id, expected)
            recovered = []
            needs_repair = any(st in ("missing", "corrupt") for st in statuses.values())
            has_good = any(st == "ok" for st in statuses.values())
            if needs_repair and has_good:
                try:
                    with self._file_lock(file_id):
                        recovered = self.storage.recover(owner, file_id, expected)
                    statuses = self.storage.replica_status(owner, file_id, expected)
                except FSError:
                    pass
            consistent = all(st == "ok" for st in statuses.values())
            reports.append({
                "file_id": file_id,
                "owner": owner,
                "replicas": statuses,
                "consistent": consistent,
                "recovered": recovered,
            })
        logger.log("system", "INTEGRITY_CHECK", "all", "SUCCESS", "files={}".format(len(reports)))
        return reports

    def system_status(self):
        servers = {s: ("online" if self.storage.is_healthy(s) else "offline")
                   for s in self.storage.server_names}
        active = [
            {
                "session_id": s.get("session_id"),
                "username": s.get("username"),
                "client_id": s.get("client_id"),
                "pid": s.get("pid"),
            }
            for s in self.sessions.active()
        ]
        meta = self._load_meta()
        distribution = {}
        for file_id in sorted(meta):
            info = meta[file_id]
            distribution[file_id] = self.storage.replica_status(
                info["owner"], file_id, info.get("sha256")
            )
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "servers": servers,
            "files": distribution,
        }

    def config_info(self):
        return {
            "storage_servers": len(self.storage.server_names),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.timeout,
            "max_file_size": self.max_file_size,
        }

    def init_system(self):
        config.ensure_directories()
        config.ensure_config_files()

    def cleanup_system(self):
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        with self._meta_lock():
            config.write_json(config.METADATA_FILE, {})
            config.write_json(config.PERMISSIONS_FILE, {})
        config.ensure_directories()
        config.ensure_config_files()
