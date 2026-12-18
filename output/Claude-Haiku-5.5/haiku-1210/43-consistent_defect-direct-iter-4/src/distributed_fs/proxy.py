"""Proxy server: sessions, permission checks, metadata, replication and locking."""
import os
import shutil
import time

from distributed_fs.concurrency import OperationQueue, ResourceLock
from distributed_fs.config import (
    CLIENTS_DIR,
    FILE_INDEX_FILE,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SERVERS_DIR,
    client_id_for_process,
    ensure_default_configs,
    ensure_dirs,
    file_lock,
    load_system_config,
    load_users,
    read_json,
    write_json,
)
from distributed_fs.errors import FSError
from distributed_fs.logger import log_event
from distributed_fs.permissions import check_permission, is_allowed, normalize_permission
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster

_INVALID_CHARS = set('/\\:*?"<>|')


def validate_file_name(name):
    if (not name or name in (".", "..") or name.startswith(".")
            or name.endswith(".tmp")
            or any(c in _INVALID_CHARS for c in name)
            or any(ord(c) < 32 for c in name)):
        raise FSError("Invalid file name.")


def _name_from_id(file_id, owner):
    prefix = f"{owner}_"
    return file_id[len(prefix):] if file_id.startswith(prefix) else file_id


class Proxy:
    """Server-side coordinator. Shared state lives in config/ and temp/ files."""

    def __init__(self):
        ensure_default_configs()
        self.system_config = load_system_config()
        self.servers = list(SERVER_NAMES)
        self.max_file_size = int(self.system_config["max_file_size"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.storage = StorageCluster(self.servers)
        self.queue = OperationQueue()
        self.sessions = SessionManager(self.system_config["max_clients"])

    # ----- helpers -----
    @staticmethod
    def _load_index():
        data = read_json(FILE_INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _load_permissions():
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _save_metadata(index, permissions):
        write_json(FILE_INDEX_FILE, index)
        write_json(PERMISSIONS_FILE, permissions)

    def get_session(self, session_id):
        if session_id is None:
            raise FSError("Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Session is not valid. Please login again.")
        return session

    def _resolve(self, username, file_name):
        """Find the file: current user's own file first, otherwise another user's file of that name."""
        index = self._load_index()
        own_id = f"{username}_{file_name}"
        if own_id in index and self.storage.has_replica(username, own_id):
            return own_id, index[own_id]
        matches = sorted(
            fid for fid, meta in index.items()
            if meta.get("name") == file_name and self.storage.has_replica(meta.get("owner", ""), fid)
        )
        if not matches:
            raise FSError("File not found.")
        fid = matches[0]
        return fid, index[fid]

    def _permission_of(self, file_id):
        return self._load_permissions().get(file_id, "private")

    def _verify(self, session, operation, file_id, owner):
        level = self._permission_of(file_id)
        username = session["username"]
        granted = check_permission(
            username, session["client_id"], operation, file_id, level,
            is_owner=(username == owner))
        if not granted:
            raise FSError("Permission denied.")
        return level

    # ----- session management -----
    def login(self, username, password):
        client_id = client_id_for_process()
        users = load_users()
        record = users.get(username)
        if not isinstance(record, dict):
            log_event(username, client_id, "LOGIN_FAILED", "-", "unknown user")
            raise FSError("Invalid username.")
        if record.get("password") != password:
            log_event(username, client_id, "LOGIN_FAILED", "-", "wrong password")
            raise FSError("Incorrect password.")
        try:
            session_id = self.sessions.register(username, client_id)
        except FSError as exc:
            log_event(username, client_id, "LOGIN_FAILED", "-", exc.message)
            raise
        log_event(username, client_id, "LOGIN_SUCCESS", "-", "success")
        return session_id

    def logout(self, session_id):
        session = self.get_session(session_id)
        self.sessions.unregister(session_id)
        log_event(session["username"], session["client_id"], "LOGOUT", "-", "success")

    def check_access(self, session_id, file_name, operation):
        """Verify that the session may perform operation on file_name; raises FSError if not."""
        session = self.get_session(session_id)
        file_id, meta = self._resolve(session["username"], file_name)
        self._verify(session, operation, file_id, meta.get("owner", ""))
        return True

    # ----- file operations -----
    def create_file(self, session_id, file_name, permission):
        session = self.get_session(session_id)
        user, client_id = session["username"], session["client_id"]
        validate_file_name(file_name)
        level = normalize_permission(permission)
        file_id = f"{user}_{file_name}"
        with file_lock("metadata"):
            index = self._load_index()
            permissions = self._load_permissions()
            if file_id in index and self.storage.has_replica(user, file_id):
                log_event(user, client_id, "CREATE_FILE", file_id, "failed: exists", permission=level)
                raise FSError("File already exists.")
            written = self.storage.write_replicas(user, file_id, "")
            now = time.time()
            index[file_id] = {
                "owner": user,
                "name": file_name,
                "size": 0,
                "created": now,
                "modified": now,
                "replicas": written,
            }
            permissions[file_id] = level
            self._save_metadata(index, permissions)
        log_event(user, client_id, "CREATE_FILE", file_id, "success", permission=level)

    def read_file(self, session_id, file_name):
        session = self.get_session(session_id)
        user, client_id = session["username"], session["client_id"]
        file_id, meta = self._resolve(user, file_name)
        owner = meta.get("owner", user)
        level = self._verify(session, "read", file_id, owner)
        size = meta.get("size")
        self.storage.recover(owner, file_id, size)
        content = self.storage.read_replica(owner, file_id)
        if content is None:
            log_event(user, client_id, "READ_FILE", file_id, "failed: missing", permission=level)
            raise FSError("File not found.")
        log_event(user, client_id, "READ_FILE", file_id, "success", permission=level)
        return content

    def write_file(self, session_id, file_name, content):
        session = self.get_session(session_id)
        user, client_id = session["username"], session["client_id"]
        content = "" if content is None else str(content)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError(f"File exceeds the {self.max_file_size // 1000}KB size limit.")
        file_id, meta = self._resolve(user, file_name)
        owner = meta.get("owner", user)
        level = self._verify(session, "write", file_id, owner)
        seq = self.queue.add(file_id, client_id, "WRITE_FILE")
        try:
            with ResourceLock(file_id, client_id, self.operation_timeout):
                written = self.storage.write_replicas(owner, file_id, content)
                with file_lock("metadata"):
                    index = self._load_index()
                    if file_id in index:
                        index[file_id].update({
                            "size": size,
                            "modified": time.time(),
                            "replicas": written,
                        })
                        write_json(FILE_INDEX_FILE, index)
        except FSError as exc:
            self.queue.complete(file_id, seq, "failed")
            log_event(user, client_id, "WRITE_FILE", file_id, "failed: " + exc.message, permission=level)
            raise
        self.queue.complete(file_id, seq, "completed")
        log_event(user, client_id, "WRITE_FILE", file_id, "success", permission=level)

    def delete_file(self, session_id, file_name):
        session = self.get_session(session_id)
        user, client_id = session["username"], session["client_id"]
        file_id, meta = self._resolve(user, file_name)
        owner = meta.get("owner", user)
        level = self._verify(session, "delete", file_id, owner)
        seq = self.queue.add(file_id, client_id, "DELETE_FILE")
        try:
            with ResourceLock(file_id, client_id, self.operation_timeout):
                self.storage.remove_replicas(owner, file_id)
                with file_lock("metadata"):
                    index = self._load_index()
                    permissions = self._load_permissions()
                    index.pop(file_id, None)
                    permissions.pop(file_id, None)
                    self._save_metadata(index, permissions)
        except FSError as exc:
            self.queue.complete(file_id, seq, "failed")
            log_event(user, client_id, "DELETE_FILE", file_id, "failed: " + exc.message, permission=level)
            raise
        self.queue.complete(file_id, seq, "completed")
        log_event(user, client_id, "DELETE_FILE", file_id, "success", permission=level)

    def search(self, session_id, keyword):
        session = self.get_session(session_id)
        user, client_id = session["username"], session["client_id"]
        needle = str(keyword).lower()
        found = self.storage.scan()
        index = self._load_index()
        permissions = self._load_permissions()
        results = []
        for file_id in sorted(found):
            entry = found[file_id]
            owner = entry["owner"]
            name = index.get(file_id, {}).get("name") or _name_from_id(file_id, owner)
            if needle not in name.lower() and needle not in file_id.lower():
                continue
            level = permissions.get(file_id, "private")
            results.append({
                "file_id": file_id,
                "name": name,
                "owner": owner,
                "servers": sorted(entry["servers"]),
                "permission": level,
                "accessible": is_allowed(level, "read", owner == user),
            })
        log_event(user, client_id, "SEARCH", keyword, f"{len(results)} matches")
        return results

    def list_files(self, session_id, owner=None):
        session = self.get_session(session_id)
        user = session["username"]
        target = owner or user
        index = self._load_index()
        permissions = self._load_permissions()
        results = []
        for file_id in sorted(index):
            meta = index[file_id]
            if meta.get("owner") != target:
                continue
            if not self.storage.has_replica(target, file_id):
                continue
            level = permissions.get(file_id, "private")
            if not is_allowed(level, "read", target == user):
                continue
            size = meta.get("size", 0)
            results.append({
                "file_id": file_id,
                "name": meta.get("name", _name_from_id(file_id, target)),
                "owner": target,
                "permission": level,
                "size": size,
                "replicas": self.storage.replica_status(target, file_id, size),
            })
        return results

    def integrity_check(self, session_id):
        session = self.get_session(session_id)
        index = self._load_index()
        report = []
        for file_id in sorted(index):
            meta = index[file_id]
            owner = meta.get("owner", "")
            size = meta.get("size")
            if not self.storage.has_replica(owner, file_id):
                continue  # stale metadata with no replicas left on any server
            status = self.storage.replica_status(owner, file_id, size)
            recovered = []
            if any(state != "OK" for state in status.values()):
                recovered = self.storage.recover(owner, file_id, size)
                status = self.storage.replica_status(owner, file_id, size)
            if all(state == "OK" for state in status.values()):
                state = "RECOVERED" if recovered else "OK"
            else:
                state = "CORRUPTED"
            report.append({
                "file_id": file_id,
                "status": state,
                "replicas": status,
                "recovered": recovered,
            })
        log_event(session["username"], session["client_id"], "INTEGRITY_CHECK", "-",
                  f"{len(report)} files checked")
        return report

    # ----- system management -----
    def system_status(self):
        sessions = self.sessions.active()
        counts = self.storage.file_counts()
        return {
            "active_sessions": len(sessions),
            "max_clients": self.sessions.max_clients,
            "active_users": sorted({str(s.get("username", "?")) for s in sessions.values()}),
            "servers": self.storage.health(),
            "distribution": counts,
            "total_files": len(self.storage.scan()),
        }

    def init_system(self):
        ensure_default_configs()
        ensure_dirs()
        log_event("-", "-", "INIT", "-", "success")

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_dirs()
        log_event("-", "-", "CLEANUP", "-", "success")
