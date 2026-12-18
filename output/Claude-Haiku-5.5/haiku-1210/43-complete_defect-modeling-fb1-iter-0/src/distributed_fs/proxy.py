"""Proxy server: authentication, sessions, permissions, replication and file operations."""

import datetime
import os
import re
import shutil
import time

from distributed_fs import opqueue
from distributed_fs.auth import UserStore
from distributed_fs.config import (CLIENTS_DIR, DEFAULT_PERMISSION, LOGS_DIR,
                                   PERMISSION_LEVELS, SERVERS_DIR, SESSION_FILE,
                                   STORAGE_SERVER_IDS, ensure_layout,
                                   load_system_config)
from distributed_fs.errors import FSError
from distributed_fs.filelock import ResourceLock
from distributed_fs.logger import log_operation
from distributed_fs.permissions import DELETE, READ, WRITE, PermissionManager
from distributed_fs.session import SessionManager
from distributed_fs.storage import FileStore, checksum_of

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


def make_file_id(owner, name):
    return "%s_%s" % (owner, name)


def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


class Proxy:
    """Proxy server that mediates every request from the clients."""

    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.system_config["cache_size"] = int(self.system_config["cache_size"])
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size_kb"]) * 1024
        self.sessionFilePath = SESSION_FILE
        self.users = UserStore()
        self.sessions = SessionManager(self.max_clients)
        self.permissions = PermissionManager()
        self.store = FileStore(STORAGE_SERVER_IDS)

    # ----- helpers -----
    def _require_session(self, session_id):
        session = self.get_session(session_id)
        if session is None:
            raise FSError("Please login first.")
        return session

    def _fail(self, user, operation, target, level, message):
        log_operation(user, operation, target, level, "FAILED: " + message)
        return FSError(message)

    @staticmethod
    def _validate_name(name):
        if not name or not NAME_PATTERN.match(name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")
        return name

    def _resolve(self, user, name):
        """Find the file for user: own file first, otherwise another user's file."""
        files = self.store.load_metadata()["files"]
        fid = make_file_id(user, name)
        if fid in files:
            return user, fid, files[fid]
        for other in sorted(files):
            if files[other].get("name") == name:
                return files[other]["owner"], other, files[other]
        raise FSError("File not found.")

    def _authorize(self, user, owner, fid, operation, name, action):
        level = self.permissions.get_level(fid)
        if not self.permissions.check(user, owner, fid, operation):
            log_operation(user, action, name, level, "FAILED: Permission denied.")
            raise FSError("Permission denied.")
        return level

    def _current_checksum(self, fid, default):
        entry = self.store.load_metadata()["files"].get(fid, {})
        return entry.get("checksum", default)

    # ----- sessions -----
    def login(self, username, password):
        if not self.users.authenticate(username, password):
            log_operation(username or "-", "LOGIN_FAILURE", "-", "-", "FAILED: Invalid username or password.")
            raise FSError("Invalid username or password.")
        try:
            session_id, client_id = self.sessions.open_session(username)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILURE", "-", "-", "FAILED: " + exc.message)
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS", detail="client=%s" % client_id)
        return session_id

    def logout(self, session_id):
        session = self.get_session(session_id)
        if session is None:
            return False
        self.sessions.close_session(session_id)
        log_operation(session["username"], "LOGOUT", "-", "-", "SUCCESS", detail=session["client_id"])
        return True

    def get_session(self, session_id):
        if not session_id:
            return None
        return self.sessions.get_session(session_id)

    # ----- file operations -----
    def create_file(self, session_id, file_name, permission=DEFAULT_PERMISSION):
        session = self._require_session(session_id)
        user = session["username"]
        name = self._validate_name(file_name)
        level = (permission or DEFAULT_PERMISSION).strip().lower()
        if level not in PERMISSION_LEVELS:
            raise self._fail(user, "CREATE_FILE", name, level,
                             "Invalid permission level. Use full, writable, readonly or private.")
        fid = make_file_id(user, name)
        digest = checksum_of(b"")
        try:
            def _create(data):
                files = data["files"]
                if fid in files:
                    raise FSError("File already exists.")
                replicas = self.store.write_replicas(user, fid, b"")
                files[fid] = {
                    "owner": user,
                    "name": name,
                    "created": _now_iso(),
                    "modified": _now_iso(),
                    "size": 0,
                    "checksum": digest,
                    "replicas": replicas,
                }
            self.store.update_metadata(_create)
            self.permissions.set_level(fid, level)
        except (FSError, OSError) as exc:
            message = exc.message if isinstance(exc, FSError) else str(exc)
            log_operation(user, "CREATE_FILE", name, level, "FAILED: " + message)
            raise
        log_operation(user, "CREATE_FILE", name, level, "SUCCESS")

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        owner, fid, meta = self._resolve(user, file_name)
        level = self._authorize(user, owner, fid, READ, file_name, "READ_FILE")

        checksum = meta.get("checksum", "")
        data = None
        repaired = []
        for _attempt in range(3):
            data, repaired = self.store.read_verified(owner, fid, checksum)
            if data is not None:
                break
            time.sleep(0.05)
            checksum = self._current_checksum(fid, checksum)
        if data is None:
            raise self._fail(user, "READ_FILE", file_name, level, "No intact replica available.")
        if repaired:
            log_operation(user, "RECOVER_REPLICA", fid, level, "SUCCESS",
                          detail="servers=%s" % ",".join(repaired))
        log_operation(user, "READ_FILE", file_name, level, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        name = self._validate_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise self._fail(user, "WRITE_FILE", name, "-",
                             "File exceeds maximum size of %dKB." % (self.max_file_size // 1024))
        owner, fid, _meta = self._resolve(user, name)
        level = self._authorize(user, owner, fid, WRITE, name, "WRITE_FILE")

        lock = ResourceLock("file_" + fid, user, timeout=self.operation_timeout, wait=0)
        if not lock.acquire():
            raise self._fail(user, "WRITE_FILE", name, level,
                             "File is being written by another process, please retry later.")
        replicas = []
        queue_path = None
        try:
            queue_path = opqueue.enqueue(session["client_id"], "WRITE_FILE", name, user)
            replicas = self.store.write_replicas(owner, fid, data)
            digest = checksum_of(data)

            def _update(store_data):
                entry = store_data["files"].get(fid)
                if entry is None:
                    raise FSError("File not found.")
                entry["size"] = len(data)
                entry["checksum"] = digest
                entry["modified"] = _now_iso()
                entry["replicas"] = replicas

            self.store.update_metadata(_update)
            opqueue.complete(queue_path, "done")
        except (FSError, OSError) as exc:
            if queue_path:
                opqueue.complete(queue_path, "failed")
            message = exc.message if isinstance(exc, FSError) else str(exc)
            log_operation(user, "WRITE_FILE", name, level, "FAILED: " + message)
            raise
        finally:
            lock.release()
        log_operation(user, "WRITE_FILE", name, level, "SUCCESS",
                      detail="owner=%s replicas=%s" % (owner, ",".join(replicas)))

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        name = self._validate_name(file_name)
        owner, fid, _meta = self._resolve(user, name)
        level = self._authorize(user, owner, fid, DELETE, name, "DELETE_FILE")

        lock = ResourceLock("file_" + fid, user, timeout=self.operation_timeout, wait=0)
        if not lock.acquire():
            raise self._fail(user, "DELETE_FILE", name, level,
                             "File is being written by another process, please retry later.")
        queue_path = None
        try:
            queue_path = opqueue.enqueue(session["client_id"], "DELETE_FILE", name, user)

            def _remove(store_data):
                if store_data["files"].pop(fid, None) is None:
                    raise FSError("File not found.")

            self.store.update_metadata(_remove)
            self.store.remove_replicas(owner, fid)
            self.permissions.remove(fid)
            opqueue.complete(queue_path, "done")
        except (FSError, OSError) as exc:
            if queue_path:
                opqueue.complete(queue_path, "failed")
            message = exc.message if isinstance(exc, FSError) else str(exc)
            log_operation(user, "DELETE_FILE", name, level, "FAILED: " + message)
            raise
        finally:
            lock.release()
        log_operation(user, "DELETE_FILE", name, level, "SUCCESS", detail="owner=%s" % owner)

    def search(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        needle = (keyword or "").lower()
        results = []
        for info in sorted(self.store.scan_locations().values(), key=lambda item: item["file_id"]):
            if needle and needle not in info["name"].lower():
                continue
            level = self.permissions.get_level(info["file_id"])
            accessible = PermissionManager.is_allowed(user, info["owner"], level, READ)
            results.append(dict(info, permission=level, accessible=accessible))
        log_operation(user, "SEARCH_FILE", keyword, "-", "SUCCESS", detail="matches=%d" % len(results))
        return results

    def ls(self, session_id, owner=None):
        session = self._require_session(session_id)
        user = session["username"]
        target = owner or user
        files = self.store.load_metadata()["files"]
        rows = []
        for fid in sorted(files):
            entry = files[fid]
            if entry.get("owner") != target:
                continue
            level = self.permissions.get_level(fid)
            if not PermissionManager.is_allowed(user, target, level, READ):
                continue
            replicas = self.store.verify(target, fid, entry.get("checksum", ""))
            rows.append({
                "file_id": fid,
                "name": entry.get("name", fid),
                "owner": target,
                "permission": level,
                "size": entry.get("size", 0),
                "replicas": replicas,
            })
        log_operation(user, "LIST_FILES", target, "-", "SUCCESS", detail="count=%d" % len(rows))
        return rows

    # ----- system operations -----
    def integrity(self):
        self.store.check_all()
        files = self.store.load_metadata()["files"]
        report = []
        for fid in sorted(files):
            entry = files[fid]
            owner = entry["owner"]
            checksum = entry.get("checksum", "")
            before = self.store.verify(owner, fid, checksum)
            repaired = []
            recoverable = True
            if any(status != "ok" for status in before.values()):
                data, repaired = self.store.read_verified(owner, fid, checksum)
                recoverable = data is not None
            after = self.store.verify(owner, fid, checksum)
            if all(status == "ok" for status in after.values()):
                status_text = "CONSISTENT"
            elif not recoverable:
                status_text = "UNRECOVERABLE"
            else:
                status_text = "DEGRADED"
            report.append({
                "file_id": fid,
                "name": entry.get("name", fid),
                "owner": owner,
                "replicas": after,
                "repaired": repaired,
                "status": status_text,
            })
        health = self.store.check_all()
        log_operation("system", "INTEGRITY_CHECK", "-", "-", "SUCCESS", detail="files=%d" % len(report))
        return {"servers": health, "files": report}

    def status(self):
        self.store.check_all()
        servers = [{
            "server_id": srv.server_id,
            "health": srv.health_status,
            "path": srv.directory_path,
            "last_check": srv.last_check_time.isoformat(timespec="seconds") if srv.last_check_time else "-",
        } for srv in self.store.servers]
        clients = [{
            "session_id": info["session_id"],
            "client_id": info.get("client_id"),
            "username": info.get("username"),
            "pid": info.get("pid"),
            "login_time": info.get("login_time"),
        } for info in self.sessions.online_sessions()]
        files = self.store.load_metadata()["files"]
        distribution = []
        for fid in sorted(files):
            entry = files[fid]
            distribution.append({
                "file_id": fid,
                "owner": entry.get("owner"),
                "name": entry.get("name", fid),
                "replicas": self.store.verify(entry["owner"], fid, entry.get("checksum", "")),
            })
        return {
            "active_clients": clients,
            "max_clients": self.max_clients,
            "servers": servers,
            "files": distribution,
        }

    def config(self):
        return {
            "storage_server_count": len(STORAGE_SERVER_IDS),
            "max_clients": self.max_clients,
            "cache_capacity_limit": self.system_config["cache_size"],
            "operation_timeout": self.operation_timeout,
            "max_file_size_kb": self.max_file_size // 1024,
        }

    def init_system(self):
        ensure_layout()

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/; config/ is preserved."""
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
        ensure_layout()
