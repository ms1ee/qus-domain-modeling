"""Proxy server: validates sessions and coordinates storage, permissions,
concurrency control and logging for every file operation."""
import os
import shutil
import time

from distributed_fs import config, logger, storage
from distributed_fs.errors import FSError
from distributed_fs.locking import (
    FileLock,
    cleanup_locks_of_pid,
    finish_operation,
    record_operation,
)
from distributed_fs.permissions import check_permission
from distributed_fs.sessions import SessionManager


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        config.ensure_layout()
        self.system_config = config.load_system_config()
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.storage_servers = list(self.system_config["storage_servers"])
        self.operation_timeout = self.system_config["operation_timeout"]
        self.max_file_size = self.system_config["max_file_size"]

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in. Use: login <username> <password>")
        return session

    @staticmethod
    def _visible(user, owner, permission):
        return owner == user or permission != "private"

    def _resolve(self, user, file_name):
        """Find the file: the user's own file first, else another user's file."""
        config.validate_file_name(file_name)
        index = storage.load_index()
        fid = storage.file_id(user, file_name)
        if fid in index:
            return user, fid, index[fid]
        matches = sorted(k for k, v in index.items() if v.get("name") == file_name)
        if not matches:
            raise FSError("File not found.")
        fid = matches[0]
        return index[fid]["owner"], fid, index[fid]

    def _run(self, session, file_name, operation, action):
        """Run an operation with queue recording and operation logging."""
        cid = session["client_id"]
        user = session["username"]
        request_id = None
        if file_name is not None:
            try:
                request_id = record_operation(file_name, cid, operation)
            except FSError:
                request_id = None
        status = "FAILED"
        try:
            result = action()
            status = "DONE"
            logger.log_event(cid, user, operation, file_name, "OK")
            return result
        except FSError as exc:
            logger.log_event(cid, user, operation, file_name, "FAILED", exc.message)
            raise
        except OSError as exc:
            message = "Storage error: {}".format(exc)
            logger.log_event(cid, user, operation, file_name, "FAILED", message)
            raise FSError(message)
        finally:
            if request_id:
                try:
                    finish_operation(file_name, request_id, status)
                except FSError:
                    pass

    # ------------------------------------------------------------------
    # session management
    # ------------------------------------------------------------------
    def login(self, username, password, client_id=None):
        cid = client_id if client_id is not None else os.getpid()
        users = config.load_users()
        if username not in users or users[username] != password:
            logger.log_event(cid, username, "LOGIN_FAILED", result="FAILED",
                             detail="invalid credentials")
            raise FSError("Login failed: invalid username or password.")
        try:
            session_id = self.sessions.login(username, cid)
        except FSError as exc:
            logger.log_event(cid, username, "LOGIN_FAILED", result="FAILED",
                             detail=exc.message)
            raise
        logger.log_event(cid, username, "LOGIN_SUCCESS", "-", "OK")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.logout(session_id)
        cleanup_locks_of_pid(session["client_id"])
        logger.log_event(session["client_id"], session["username"], "LOGOUT", "-", "OK")

    # ------------------------------------------------------------------
    # file operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission="full"):
        session = self._session(session_id)
        user = session["username"]
        cid = session["client_id"]
        config.validate_file_name(file_name)
        level = config.PERMISSION_ALIASES.get(str(permission).lower())
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, private or shared.")
        fid = storage.file_id(user, file_name)

        def action():
            with FileLock("file_{}".format(fid), user, timeout=self.operation_timeout, wait=0):
                if fid in storage.load_index():
                    raise FSError("File already exists.")
                written = storage.write_replicas(user, fid, "", self.storage_servers)
                now = _now()
                entry = {
                    "owner": user,
                    "name": file_name,
                    "permission": level,
                    "size": 0,
                    "created": now,
                    "modified": now,
                    "replicas": written,
                }

                def add(files):
                    files[fid] = entry

                storage.update_index(add, user)
            logger.log_event(cid, user, "CREATE_FILE_DETAIL", file_name, "OK",
                             "permission={}".format(level))

        self._run(session, file_name, "CREATE_FILE", action)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        cid = session["client_id"]

        def action():
            owner, fid, meta = self._resolve(user, file_name)
            if not check_permission(user, owner, meta["permission"], "read", file_name, cid):
                raise FSError("Permission denied.")
            rep = storage.integrity(owner, fid, self.storage_servers, cid, user, repair=False)
            if rep["status"] == "LOST":
                raise FSError("File content is unavailable on all storage servers.")
            if any(state not in ("ok", "offline") for state in rep["replicas"].values()):
                try:
                    with FileLock("file_{}".format(fid), user,
                                  timeout=self.operation_timeout, wait=0):
                        rep = storage.integrity(owner, fid, self.storage_servers,
                                                cid, user, repair=True)
                except FSError:
                    pass
            if rep["content"] is None:
                raise FSError("File content is unavailable on all storage servers.")
            return rep["content"]

        return self._run(session, file_name, "READ_FILE", action)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        cid = session["client_id"]
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")

        def action():
            owner, fid, meta = self._resolve(user, file_name)
            if not check_permission(user, owner, meta["permission"], "write", file_name, cid):
                raise FSError("Permission denied.")
            with FileLock("file_{}".format(fid), user, timeout=self.operation_timeout, wait=0):
                written = storage.write_replicas(owner, fid, content, self.storage_servers)

                def update(files):
                    if fid in files:
                        files[fid]["size"] = size
                        files[fid]["modified"] = _now()
                        files[fid]["replicas"] = written

                storage.update_index(update, user)

        self._run(session, file_name, "WRITE_FILE", action)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        cid = session["client_id"]

        def action():
            owner, fid, meta = self._resolve(user, file_name)
            if not check_permission(user, owner, meta["permission"], "delete", file_name, cid):
                raise FSError("Permission denied.")
            with FileLock("file_{}".format(fid), user, timeout=self.operation_timeout, wait=0):
                storage.delete_replicas(owner, fid, self.storage_servers)
                storage.update_index(lambda files: files.pop(fid, None), user)

        self._run(session, file_name, "DELETE_FILE", action)

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user

        def action():
            index = storage.load_index()
            rows = []
            for fid, meta in sorted(index.items()):
                if meta.get("owner") != target:
                    continue
                if not self._visible(user, target, meta.get("permission")):
                    continue
                dist = {}
                for srv in self.storage_servers:
                    if not storage.is_server_online(srv):
                        dist[srv] = "offline"
                    elif os.path.isfile(storage.replica_file(srv, target, fid)):
                        dist[srv] = "ok"
                    else:
                        dist[srv] = "missing"
                rows.append({
                    "name": meta.get("name"),
                    "file_id": fid,
                    "owner": target,
                    "permission": meta.get("permission"),
                    "size": meta.get("size", 0),
                    "created": meta.get("created"),
                    "distribution": dist,
                })
            return rows

        return self._run(session, None, "LIST_FILES", action)

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = str(keyword).lower()

        def action():
            index = storage.load_index()
            results = []
            for fid, meta in sorted(index.items()):
                if needle not in str(meta.get("name", "")).lower():
                    continue
                if not self._visible(user, meta["owner"], meta["permission"]):
                    continue
                locations = [
                    srv for srv in self.storage_servers
                    if storage.is_server_online(srv)
                    and os.path.isfile(storage.replica_file(srv, meta["owner"], fid))
                ]
                results.append({
                    "file_id": fid,
                    "name": meta["name"],
                    "owner": meta["owner"],
                    "permission": meta["permission"],
                    "locations": locations,
                })
            return results

        return self._run(session, None, "SEARCH_FILES", action)

    def integrity_check(self, session_id):
        session = self._session(session_id)
        user = session["username"]
        cid = session["client_id"]

        def action():
            index = storage.load_index()
            rows = []
            for fid, meta in sorted(index.items()):
                row = {"file_id": fid, "name": meta.get("name"), "owner": meta.get("owner")}
                try:
                    with FileLock("file_{}".format(fid), user,
                                  timeout=self.operation_timeout, wait=0):
                        rep = storage.integrity(meta["owner"], fid, self.storage_servers,
                                                cid, user, repair=True)
                    row["status"] = rep["status"]
                    row["replicas"] = rep["replicas"]
                except FSError:
                    row["status"] = "SKIPPED"
                    row["replicas"] = {}
                rows.append(row)
            return rows

        return self._run(session, None, "INTEGRITY_CHECK", action)

    # ------------------------------------------------------------------
    # system management
    # ------------------------------------------------------------------
    def status(self):
        servers = storage.server_status(self.storage_servers)
        index = storage.load_index()
        distribution = {srv: 0 for srv in self.storage_servers}
        for fid, meta in index.items():
            for srv in self.storage_servers:
                if servers[srv] == "online" and os.path.isfile(
                        storage.replica_file(srv, meta.get("owner"), fid)):
                    distribution[srv] += 1
        return {
            "active_sessions": self.sessions.count_active(),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "distribution": distribution,
            "total_files": len(index),
        }

    def init(self):
        config.ensure_layout()
        for srv in self.storage_servers:
            os.makedirs(storage.server_dir(srv), exist_ok=True)
        logger.log_event(os.getpid(), "-", "INIT", "-", "OK")

    def cleanup(self):
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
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
        for srv in self.storage_servers:
            os.makedirs(storage.server_dir(srv), exist_ok=True)
        logger.log_event(os.getpid(), "-", "CLEANUP", "-", "OK")
