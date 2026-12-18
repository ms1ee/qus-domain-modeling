"""Proxy server: authentication, sessions, permissions, locking and file operations."""

import os
import shutil
import threading

from distributed_fs.common import (CLIENTS_DIR, DEFAULT_PERMISSION, LOGS_DIR,
                                   PERMISSION_DENIED_MESSAGE, PERMISSION_LEVELS,
                                   SERVER_NAMES, SERVERS_DIR, FSError,
                                   ensure_base_dirs, file_id, now_str, sha256_bytes,
                                   validate_file_name)
from distributed_fs.config import (ensure_config_files, load_permissions,
                                   load_system_config, load_users, save_permissions)
from distributed_fs.locks import FileLock, complete_operation, enqueue_operation
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster, load_metadata, save_metadata

METADATA_RESOURCE = "metadata"

# Permission levels apply to non-owners. The owner always has full access to their own file.
_ACCESS_RULES = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def is_access_granted(level, is_owner, operation):
    if is_owner:
        return True
    return operation in _ACCESS_RULES.get(level, set())


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_config_files()
        config = load_system_config()
        self.config = config
        self.system_config = {
            "cache_size": int(config.get("cache_size", 5)),
            "max_clients": int(config.get("max_clients", 3)),
            "operation_timeout": int(config.get("operation_timeout", 30)),
            "replica_count": int(config.get("replica_count", 2)),
            "max_file_size": int(config.get("max_file_size", 500 * 1024)),
            "storage_servers": list(SERVER_NAMES),
        }
        self.users = load_users()
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.storage = StorageCluster(SERVER_NAMES)
        self._mutex = threading.RLock()

    # ------------------------------------------------------------------ helpers
    def _username(self, session_id):
        if not session_id:
            raise FSError("Not logged in. Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Session is not active. Please login again.")
        return session["username"]

    @staticmethod
    def _resolve(meta, username, file_name):
        own = file_id(username, file_name)
        if own in meta:
            return own
        for key in sorted(meta):
            if meta[key].get("name") == file_name:
                return key
        raise FSError("File not found.")

    def _check_access(self, username, operation, fid, entry):
        level = load_permissions().get(fid, DEFAULT_PERMISSION)
        is_owner = username == entry.get("owner")
        granted = is_access_granted(level, is_owner, operation)
        log_permission_check(username, operation, fid, level, granted)
        if not granted:
            raise FSError(PERMISSION_DENIED_MESSAGE)

    @staticmethod
    def _mutate_metadata(username, mutator):
        with FileLock(METADATA_RESOURCE, owner=username, wait=5.0):
            meta = load_metadata()
            result = mutator(meta)
            save_metadata(meta)
            return result

    # --------------------------------------------------------------- sessions
    def login(self, username, password):
        with self._mutex:
            expected = self.users.get(username)
            if expected is None or expected != password:
                log_operation(username or "-", "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
                raise FSError("Invalid username or password.")
            session_id = self.sessions.create(username, os.getpid())
            log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", "session=" + session_id)
            return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            return
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS", "session=" + session_id)

    # ----------------------------------------------------------- file actions
    def create_file(self, session_id, file_name, permission=DEFAULT_PERMISSION):
        username = self._username(session_id)
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: " + ", ".join(PERMISSION_LEVELS) + ".")
        fid = file_id(username, file_name)
        empty = b""
        checksum = sha256_bytes(empty)

        def add(meta):
            if fid in meta:
                raise FSError("File already exists.")
            self.storage.write_all(username, fid, empty)
            stamp = now_str()
            meta[fid] = {
                "owner": username,
                "name": file_name,
                "created": stamp,
                "modified": stamp,
                "size": 0,
                "checksum": checksum,
                "replica_servers": list(SERVER_NAMES),
            }
            perms = load_permissions()
            perms[fid] = permission
            save_permissions(perms)

        try:
            self._mutate_metadata(username, add)
        except FSError as exc:
            log_operation(username, "CREATE_FILE", fid, "FAILED", exc.message)
            raise
        log_operation(username, "CREATE_FILE", fid, "SUCCESS", "permission=" + permission)
        return fid

    def read_file(self, session_id, file_name):
        username = self._username(session_id)
        meta = load_metadata()
        fid = self._resolve(meta, username, file_name)
        entry = meta[fid]
        self._check_access(username, "read", fid, entry)
        try:
            data = self.storage.read_valid(entry["owner"], fid, entry["checksum"])
        except FSError as exc:
            log_operation(username, "READ_FILE", fid, "FAILED", exc.message)
            raise
        log_operation(username, "READ_FILE", fid, "SUCCESS", "size={}".format(len(data)))
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        username = self._username(session_id)
        data = str(content).encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise FSError("File exceeds the 500KB size limit.")
        meta = load_metadata()
        fid = self._resolve(meta, username, file_name)
        entry = meta[fid]
        self._check_access(username, "write", fid, entry)
        with FileLock(fid, owner=username, timeout=self.system_config["operation_timeout"],
                      wait=0.0):
            ts = enqueue_operation(fid, username, "WRITE_FILE")
            status = "FAILED"
            try:
                self.storage.write_all(entry["owner"], fid, data)
                size = len(data)
                checksum = sha256_bytes(data)

                def update(meta_now):
                    if fid in meta_now:
                        meta_now[fid].update({"size": size, "checksum": checksum,
                                              "modified": now_str()})

                self._mutate_metadata(username, update)
                log_operation(username, "WRITE_FILE", fid, "SUCCESS", "size={}".format(size))
                status = "SUCCESS"
            except FSError as exc:
                log_operation(username, "WRITE_FILE", fid, "FAILED", exc.message)
                raise
            finally:
                complete_operation(fid, ts, username, status)

    def delete_file(self, session_id, file_name):
        username = self._username(session_id)
        meta = load_metadata()
        fid = self._resolve(meta, username, file_name)
        entry = meta[fid]
        self._check_access(username, "delete", fid, entry)
        with FileLock(fid, owner=username, timeout=self.system_config["operation_timeout"],
                      wait=0.0):
            ts = enqueue_operation(fid, username, "DELETE_FILE")
            status = "FAILED"
            try:
                self.storage.delete_all(entry["owner"], fid)

                def remove(meta_now):
                    meta_now.pop(fid, None)
                    perms = load_permissions()
                    perms.pop(fid, None)
                    save_permissions(perms)

                self._mutate_metadata(username, remove)
                log_operation(username, "DELETE_FILE", fid, "SUCCESS")
                status = "SUCCESS"
            except FSError as exc:
                log_operation(username, "DELETE_FILE", fid, "FAILED", exc.message)
                raise
            finally:
                complete_operation(fid, ts, username, status)

    def search_files(self, session_id, keyword):
        username = self._username(session_id)
        meta = load_metadata()
        needle = str(keyword).lower()
        results = []
        for fid in sorted(meta):
            entry = meta[fid]
            if needle in entry.get("name", "").lower():
                results.append({
                    "file": fid,
                    "owner": entry["owner"],
                    "name": entry["name"],
                    "locations": self.storage.locate(entry["owner"], fid),
                })
        log_operation(username, "SEARCH_FILES", keyword, "SUCCESS", "matches={}".format(len(results)))
        return results

    def file_distribution(self):
        meta = load_metadata()
        perms = load_permissions()
        result = []
        for fid in sorted(meta):
            entry = meta[fid]
            result.append({
                "file": fid,
                "owner": entry["owner"],
                "name": entry["name"],
                "permission": perms.get(fid, DEFAULT_PERMISSION),
                "size": entry.get("size", 0),
                "replicas": list(entry.get("replica_servers", [])),
                "locations": self.storage.locate(entry["owner"], fid),
            })
        return result

    def list_files(self, session_id, owner=None):
        username = self._username(session_id)
        target = owner or username
        files = [f for f in self.file_distribution() if f["owner"] == target]
        log_operation(username, "LIST_FILES", target, "SUCCESS", "count={}".format(len(files)))
        return files

    # ------------------------------------------------------- system functions
    def system_status(self):
        return {
            "active_sessions": self.sessions.count(),
            "max_clients": self.system_config["max_clients"],
            "servers": self.storage.health(),
            "files": self.file_distribution(),
        }

    def integrity_check(self):
        meta = load_metadata()
        results = []
        for fid in sorted(meta):
            entry = meta[fid]
            report = self.storage.check_integrity(entry["owner"], fid, entry["checksum"])
            report["file"] = fid
            report["owner"] = entry["owner"]
            results.append(report)
        log_operation("system", "INTEGRITY_CHECK", "-", "DONE", "files={}".format(len(results)))
        return results

    def get_config(self):
        return {
            "storage_servers": len(SERVER_NAMES),
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def initialize(self):
        ensure_base_dirs()
        ensure_config_files()
        log_operation("system", "INIT", "-", "SUCCESS")

    def cleanup(self):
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
        ensure_base_dirs()
        save_permissions({})
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
