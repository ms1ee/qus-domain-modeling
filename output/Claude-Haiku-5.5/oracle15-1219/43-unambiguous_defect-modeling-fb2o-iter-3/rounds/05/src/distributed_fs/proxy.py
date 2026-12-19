"""Proxy server: authentication, permissions, storage coordination and logging."""

import os
import shutil
import time

from distributed_fs import auth, permissions, storage
from distributed_fs.common import (
    CLIENTS_DIR, LOGS_DIR, MAX_FILE_SIZE, SERVERS_DIR, STORAGE_SERVERS, TEMP_DIR,
    FSError, ensure_config_files, ensure_directories, load_system_config,
    make_file_id, now_iso, unique_token, validate_file_name, write_json,
)
from distributed_fs.locking import ResourceLock
from distributed_fs.oplog import log_operation


class Proxy:
    def __init__(self):
        ensure_directories()
        ensure_config_files()
        cfg = load_system_config()
        self.system_config = {
            "storage_servers": list(STORAGE_SERVERS),
            "storage_server_count": len(STORAGE_SERVERS),
            "max_clients": int(cfg["max_clients"]),
            "cache_size": int(cfg["cache_size"]),
            "operation_timeout": int(cfg["operation_timeout"]),
            "max_file_size": MAX_FILE_SIZE,
        }

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        session = auth.get_session(session_id)
        if session is None:
            raise FSError("Please login first.")
        return session

    def _enqueue(self, session, operation, target):
        """Write an operation queue entry into temp/ (entries stay after completion)."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        entry = {
            "client_id": session["client_id"],
            "request_timestamp": now_iso(),
            "operation": operation,
            "target": target,
            "user": session["username"],
        }
        name = (f"queue_{time.time_ns()}_{session['client_id']}_"
                f"{operation}_{unique_token()}.json")
        write_json(os.path.join(TEMP_DIR, name), entry)
        return name

    def _resolve(self, user, file_name):
        """Own file first; otherwise another user's file with the same name."""
        files = storage.load_metadata()["files"]
        own = files.get(make_file_id(user, file_name))
        if own is not None:
            return own
        others = sorted(
            (m for m in files.values() if m["name"] == file_name and m["owner"] != user),
            key=lambda m: m["file_id"],
        )
        return others[0] if others else None

    def _require_file(self, user, file_name):
        meta = self._resolve(user, file_name)
        if meta is None:
            raise FSError("File not found.")
        return meta

    def _lock_file(self, file_id, user):
        lock = ResourceLock(f"file_{file_id}", owner=user,
                            timeout=self.system_config["operation_timeout"])
        if not lock.acquire(wait=0):
            raise FSError("File is being written by another process, please retry later.")
        return lock

    def _audited(self, user, operation, target, action):
        try:
            result = action()
        except FSError as exc:
            log_operation(user, operation, target, "FAILED", reason=str(exc))
            raise
        log_operation(user, operation, target, "SUCCESS")
        return result

    # ----------------------------------------------------------------- sessions
    def login(self, username, password):
        """Authenticate and return a session id."""
        if not auth.authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", reason="invalid credentials")
            raise FSError("Login failed: invalid username or password.")
        client_id = f"client_{os.getpid()}"
        try:
            session = auth.register_session(username, client_id,
                                            self.system_config["max_clients"])
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "REJECTED", reason=str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", client=client_id)
        return session["session_id"]

    def logout(self, session_id):
        session = self._session(session_id)
        auth.remove_session(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS", client=session["client_id"])

    # ---------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission="private"):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        permissions.validate_level(permission)
        self._enqueue(session, "CREATE_FILE", file_name)
        meta = storage.new_metadata(user, file_name, "")
        file_id = meta["file_id"]

        def action():
            lock = self._lock_file(file_id, user)
            try:
                if file_id in storage.load_metadata()["files"]:
                    raise FSError("File already exists.")
                storage.write_replicas(meta, "")
                storage.update_metadata(lambda files: files.__setitem__(file_id, meta),
                                        self.system_config["operation_timeout"])
                permissions.set_level(file_id, permission)
            finally:
                lock.release()

        self._audited(user, "CREATE_FILE", file_id, action)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        self._enqueue(session, "READ_FILE", file_name)

        def action():
            meta = self._require_file(user, file_name)
            permissions.check_access(user, meta["owner"], meta["file_id"], "read")
            return storage.read_content(meta)

        return self._audited(user, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        size = len(content.encode("utf-8"))
        if size > MAX_FILE_SIZE:
            raise FSError("File exceeds the 500KB size limit.")
        self._enqueue(session, "WRITE_FILE", file_name)

        def action():
            meta = self._require_file(user, file_name)
            permissions.check_access(user, meta["owner"], meta["file_id"], "write")
            file_id = meta["file_id"]
            lock = self._lock_file(file_id, user)
            try:
                new_meta = dict(meta, size=size, checksum=storage.content_checksum(content),
                                updated=now_iso())
                storage.write_replicas(new_meta, content)
                storage.update_metadata(lambda files: files.__setitem__(file_id, new_meta),
                                        self.system_config["operation_timeout"])
            finally:
                lock.release()

        self._audited(user, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        self._enqueue(session, "DELETE_FILE", file_name)

        def action():
            meta = self._require_file(user, file_name)
            permissions.check_access(user, meta["owner"], meta["file_id"], "delete")
            file_id = meta["file_id"]
            lock = self._lock_file(file_id, user)
            try:
                storage.remove_replicas(meta)
                storage.update_metadata(lambda files: files.pop(file_id, None),
                                        self.system_config["operation_timeout"])
                permissions.remove_level(file_id)
            finally:
                lock.release()

        self._audited(user, "DELETE_FILE", file_name, action)

    def verify_read(self, session_id, file_name):
        """Permission check used before serving a cached copy."""
        session = self._session(session_id)
        user = session["username"]
        meta = self._require_file(user, file_name)
        permissions.check_access(user, meta["owner"], meta["file_id"], "read")

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = keyword.lower()
        results = []
        for file_id, meta in sorted(storage.load_metadata()["files"].items()):
            if needle not in meta["name"].lower():
                continue
            allowed, _ = permissions.evaluate(user, meta["owner"], file_id, "read")
            if allowed:
                results.append({"file_id": file_id, "owner": meta["owner"],
                                "name": meta["name"], "replicas": list(meta["replicas"])})
        log_operation(user, "SEARCH_FILES", keyword, "SUCCESS", count=len(results))
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        results = []
        for file_id, meta in sorted(storage.load_metadata()["files"].items()):
            if meta["owner"] != target:
                continue
            allowed, level = permissions.evaluate(user, meta["owner"], file_id, "read")
            if not allowed:
                continue
            results.append({
                "file_id": file_id,
                "owner": meta["owner"],
                "name": meta["name"],
                "size": meta["size"],
                "permission": level,
                "created": meta["created"],
                "replicas": storage.replica_states(meta),
            })
        log_operation(user, "LIST_FILES", target, "SUCCESS", count=len(results))
        return results

    # ----------------------------------------------------------- system ops
    def integrity_check(self, session_id=None):
        user = "-"
        session = auth.get_session(session_id) if session_id else None
        if session is not None:
            user = session["username"]
        results = storage.integrity_report(repair=True)
        log_operation(user, "INTEGRITY_CHECK", "-", "SUCCESS", files=len(results))
        return results

    def status(self, session_id=None):
        clients = [
            {
                "client_id": s.get("client_id"),
                "username": s.get("username"),
                "pid": s.get("pid"),
                "login_time": s.get("login_time", "-"),
            }
            for s in auth.active_sessions()
        ]
        files = storage.load_metadata()["files"]
        distribution = {server: [] for server in STORAGE_SERVERS}
        for file_id, meta in sorted(files.items()):
            for server in meta["replicas"]:
                distribution.setdefault(server, []).append(file_id)
        return {
            "active_clients": clients,
            "max_clients": self.system_config["max_clients"],
            "storage_servers": storage.server_status(),
            "file_distribution": distribution,
            "file_count": len(files),
        }

    def get_config(self):
        return {
            "storage_server_count": self.system_config["storage_server_count"],
            "max_clients": self.system_config["max_clients"],
            "cache_capacity_limit": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def init_system(self):
        ensure_directories()
        ensure_config_files()

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) and keep config/."""
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for entry in os.listdir(base):
                path = os.path.join(base, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_directories()
