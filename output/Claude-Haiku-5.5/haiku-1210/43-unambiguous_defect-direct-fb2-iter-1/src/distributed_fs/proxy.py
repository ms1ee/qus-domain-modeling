"""Proxy server: coordinates sessions, permissions, replicas, locking and logging."""
import os
import shutil
import time
import uuid

from distributed_fs import config_manager as cm
from distributed_fs import oplog
from distributed_fs import permissions as perms
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, TEMP_DIR, ensure_layout
from distributed_fs.session import SessionStore
from distributed_fs.storage import Storage, sha256, validate_file_name

BUSY_MESSAGE = "File is being written by another process, please retry later."
SYSTEM_BUSY_MESSAGE = "System busy, please retry later."


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _clear_dir(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError:
            pass


class Proxy:
    def __init__(self):
        cm.ensure_config()
        ensure_layout()
        self.system_config = cm.load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 512000))
        self.storage = Storage(self.system_config)
        self.sessions = SessionStore(self.system_config)
        lock = self._meta_lock()
        try:
            self._scan(repair=True)
        finally:
            lock.release()

    # ----- locking and helpers -----
    def _meta_lock(self):
        lock = FileLock("meta", timeout=self.timeout)
        if not lock.acquire(wait=self.timeout):
            raise FSError(SYSTEM_BUSY_MESSAGE)
        return lock

    def _file_lock(self, file_id):
        lock = FileLock("file_" + file_id, timeout=self.timeout)
        if not lock.acquire(wait=0.0):
            raise FSError(BUSY_MESSAGE)
        return lock

    def _user(self, session_id):
        rec = self.sessions.get(session_id)
        if rec is None:
            raise FSError("Not logged in. Please login first.")
        return rec["username"]

    def _fail(self, user, operation, target, message):
        oplog.record(user, operation, target, "FAILED", message)
        return FSError(message)

    def _enqueue(self, session_id, operation, target):
        """Write an operation queue file into temp/; these files remain after completion."""
        rec = self.sessions.get(session_id) or {}
        client_id = rec.get("client_id", "unknown")
        entry = {
            "client_id": client_id,
            "username": rec.get("username"),
            "request_timestamp": time.time(),
            "operation": operation,
            "target": target,
        }
        name = f"queue_{time.time_ns()}_{client_id}_{operation}_{uuid.uuid4().hex[:6]}.json"
        cm.write_json(os.path.join(TEMP_DIR, name), entry)

    def _resolve(self, user, file_name):
        """Own file first, otherwise another user's file with the same name."""
        index = self.storage.load_index()
        own_id = f"{user}_{file_name}"
        if own_id in index:
            return own_id, index[own_id]
        others = sorted(fid for fid, m in index.items() if m.get("name") == file_name and m.get("owner") != user)
        if others:
            return others[0], index[others[0]]
        return None, None

    def _verify(self, user, owner, file_id, operation):
        level = perms.get_level(perms.load_permissions(), file_id)
        return perms.verify(user, owner, file_id, level, operation)

    def _new_meta(self, owner, name, data):
        return {
            "owner": owner,
            "name": name,
            "created": _now(),
            "updated": _now(),
            "size": len(data),
            "checksum": sha256(data),
            "replicas": list(self.storage.servers),
        }

    def _summary(self, file_id, meta, plist):
        return {
            "file": file_id,
            "name": meta.get("name"),
            "owner": meta.get("owner"),
            "permission": perms.get_level(plist, file_id),
            "size": meta.get("size", 0),
            "locations": self.storage.locations(meta, file_id),
        }

    def _scan(self, repair):
        index = self.storage.load_index()
        results = []
        for file_id, meta in sorted(index.items()):
            states, status = self.storage.check_file(meta, file_id, repair=repair)
            results.append({"file": file_id, "replicas": states, "status": status})
        return results

    # ----- session operations -----
    def login(self, username, password):
        users = cm.load_users()
        entry = users.get(username)
        if not isinstance(entry, dict) or entry.get("password") != password:
            oplog.record(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        client_id = f"client_{os.getpid()}"
        try:
            session_id = self.sessions.create(username, client_id)
        except FSError as e:
            oplog.record(username, "LOGIN_FAILED", "-", "REJECTED", str(e))
            raise
        oplog.record(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id} client={client_id}")
        return session_id

    def logout(self, session_id):
        user = self._user(session_id)
        self.sessions.remove(session_id)
        oplog.record(user, "LOGOUT", "-", "SUCCESS")

    # ----- file operations -----
    def create_file(self, session_id, file_name, permission):
        user = self._user(session_id)
        validate_file_name(file_name)
        if permission not in perms.PERMISSION_LEVELS:
            raise self._fail(user, "CREATE_FILE", file_name, "Invalid permission. Use full, writable, readonly or private.")
        file_id = f"{user}_{file_name}"
        self._enqueue(session_id, "CREATE_FILE", file_id)
        file_lock = self._file_lock(file_id)
        try:
            meta_lock = self._meta_lock()
            try:
                index = self.storage.load_index()
                if file_id in index:
                    raise self._fail(user, "CREATE_FILE", file_id, "File already exists.")
                data = b""
                self.storage.write_replicas(user, file_id, data)
                index[file_id] = self._new_meta(user, file_name, data)
                self.storage.save_index(index)
                plist = perms.load_permissions()
                plist[file_id] = permission
                perms.save_permissions(plist)
            finally:
                meta_lock.release()
        finally:
            file_lock.release()
        oplog.record(user, "CREATE_FILE", file_id, "SUCCESS", f"permission={permission}")

    def read_file(self, session_id, file_name):
        user = self._user(session_id)
        validate_file_name(file_name)
        file_id, meta = self._resolve(user, file_name)
        if meta is None:
            raise self._fail(user, "READ_FILE", file_name, "File not found.")
        if not self._verify(user, meta["owner"], file_id, "read"):
            raise self._fail(user, "READ_FILE", file_id, "Permission denied.")
        meta_lock = self._meta_lock()
        try:
            index = self.storage.load_index()
            meta = index.get(file_id)
            if meta is None:
                raise self._fail(user, "READ_FILE", file_id, "File not found.")
            content = self.storage.read_content(meta, file_id)
            self.storage.check_file(meta, file_id, repair=True)
        finally:
            meta_lock.release()
        oplog.record(user, "READ_FILE", file_id, "SUCCESS", f"owner={meta['owner']}")
        return content

    def write_file(self, session_id, file_name, content):
        user = self._user(session_id)
        validate_file_name(file_name)
        file_id, meta = self._resolve(user, file_name)
        if meta is None:
            raise self._fail(user, "WRITE_FILE", file_name, "File not found.")
        if not self._verify(user, meta["owner"], file_id, "write"):
            raise self._fail(user, "WRITE_FILE", file_id, "Permission denied.")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise self._fail(user, "WRITE_FILE", file_id,
                             f"File too large. Limit is {self.max_file_size // 1024}KB.")
        self._enqueue(session_id, "WRITE_FILE", file_id)
        file_lock = self._file_lock(file_id)
        try:
            meta_lock = self._meta_lock()
            try:
                index = self.storage.load_index()
                meta = index.get(file_id)
                if meta is None:
                    raise self._fail(user, "WRITE_FILE", file_id, "File not found.")
                self.storage.write_replicas(meta["owner"], file_id, data)
                meta.update({
                    "size": len(data),
                    "checksum": sha256(data),
                    "updated": _now(),
                    "replicas": list(self.storage.servers),
                })
                index[file_id] = meta
                self.storage.save_index(index)
            finally:
                meta_lock.release()
        finally:
            file_lock.release()
        oplog.record(user, "WRITE_FILE", file_id, "SUCCESS", f"size={len(data)}")

    def delete_file(self, session_id, file_name):
        user = self._user(session_id)
        validate_file_name(file_name)
        file_id, meta = self._resolve(user, file_name)
        if meta is None:
            raise self._fail(user, "DELETE_FILE", file_name, "File not found.")
        if not self._verify(user, meta["owner"], file_id, "delete"):
            raise self._fail(user, "DELETE_FILE", file_id, "Permission denied.")
        self._enqueue(session_id, "DELETE_FILE", file_id)
        file_lock = self._file_lock(file_id)
        try:
            meta_lock = self._meta_lock()
            try:
                index = self.storage.load_index()
                meta = index.pop(file_id, None)
                if meta is None:
                    raise self._fail(user, "DELETE_FILE", file_id, "File not found.")
                self.storage.save_index(index)
                plist = perms.load_permissions()
                plist.pop(file_id, None)
                perms.save_permissions(plist)
                self.storage.remove_replicas(meta["owner"], file_id)
            finally:
                meta_lock.release()
        finally:
            file_lock.release()
        oplog.record(user, "DELETE_FILE", file_id, "SUCCESS")

    def search(self, session_id, keyword):
        user = self._user(session_id)
        index = self.storage.load_index()
        plist = perms.load_permissions()
        keyword_lower = keyword.lower()
        results = []
        for file_id in sorted(index):
            meta = index[file_id]
            if keyword_lower not in str(meta.get("name", "")).lower():
                continue
            if not self._verify(user, meta["owner"], file_id, "read"):
                continue
            results.append(self._summary(file_id, meta, plist))
        oplog.record(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, target=None):
        user = self._user(session_id)
        target = target or user
        index = self.storage.load_index()
        plist = perms.load_permissions()
        results = []
        for file_id in sorted(index):
            meta = index[file_id]
            if meta.get("owner") != target:
                continue
            if not self._verify(user, meta["owner"], file_id, "read"):
                continue
            results.append(self._summary(file_id, meta, plist))
        oplog.record(user, "LIST_FILES", target, "SUCCESS", f"count={len(results)}")
        return results

    # ----- system operations -----
    def status(self):
        servers = {}
        for server in self.storage.servers:
            servers[server] = "ONLINE" if os.path.isdir(self.storage.server_dir(server)) else "OFFLINE"
        distribution = {}
        index = self.storage.load_index()
        for file_id, meta in sorted(index.items()):
            states, _ = self.storage.check_file(meta, file_id, repair=False)
            distribution[file_id] = {
                "owner": meta.get("owner"),
                "servers": [s for s in self.storage.servers if states.get(s) == "OK"],
            }
        return {"clients": self.sessions.active(), "servers": servers, "distribution": distribution}

    def integrity(self):
        lock = self._meta_lock()
        try:
            results = self._scan(repair=True)
        finally:
            lock.release()
        oplog.record("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    def config(self):
        return dict(self.system_config)

    def init(self):
        cm.ensure_config()
        ensure_layout()

    def cleanup(self):
        lock = self._meta_lock()
        try:
            for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
                _clear_dir(directory)
        finally:
            lock.release()
        ensure_layout()
