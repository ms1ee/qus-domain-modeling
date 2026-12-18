"""Proxy server: the middle tier between clients and storage servers."""
import os
import re
import time

from distributed_fs.concurrency import FileLock, OperationQueue
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation
from distributed_fs.permissions import PERMISSION_LEVELS, check_access, check_and_log
from distributed_fs.session import SessionManager
from distributed_fs.settings import ensure_default_configs, ensure_directories, load_system_config
from distributed_fs.storage import StorageManager, load_file_meta, save_file_meta, sha256_hex

NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
BUSY_MESSAGE = "File is being written by another process, please retry later."
NOT_FOUND_MESSAGE = "File not found."
NO_SESSION_MESSAGE = "Please login first."
PERMISSION_DENIED_MESSAGE = "Permission denied."


class Proxy:
    def __init__(self):
        ensure_directories()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.max_file_size = int(self.system_config["max_file_size"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.sessions = SessionManager(int(self.system_config["max_clients"]))
        self.storage = StorageManager(self.system_config)

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        if not session_id:
            raise FSError(NO_SESSION_MESSAGE)
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError(NO_SESSION_MESSAGE)
        return session

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.fullmatch(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")

    def _resolve(self, user, file_name):
        """Find a file: the user's own file first, otherwise another user's file of that name."""
        files = self.storage.list_files()
        own = "{}_{}".format(user, file_name)
        if own in files:
            return files[own]["owner"], own
        for ident in sorted(files):
            if files[ident]["name"] == file_name:
                return files[ident]["owner"], ident
        return None

    def _permission_of(self, ident):
        return load_file_meta().get(ident, {}).get("permission", "private")

    def _sha_of(self, ident):
        return load_file_meta().get(ident, {}).get("sha256")

    def _meta_update(self, ident, fields):
        with FileLock("file_meta", stale_after=self.operation_timeout, wait=5,
                      error_message="Metadata is busy, please retry later."):
            meta = load_file_meta()
            if fields is None:
                meta.pop(ident, None)
            else:
                meta.setdefault(ident, {}).update(fields)
            save_file_meta(meta)

    def _invalidate_caches(self, file_name):
        """Remove a changed file from every active client's cache."""
        for session in self.sessions.active():
            cache_dir = session.get("cache_dir")
            if not cache_dir:
                continue
            path = os.path.join(cache_dir, file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    @staticmethod
    def _with_queue(client_id, op_type, target, action):
        """Run action while recording it in the operation queue (temp/)."""
        op_path = OperationQueue.record(client_id, op_type, target)
        try:
            result = action()
        except Exception:
            OperationQueue.update(op_path, "failed")
            raise
        OperationQueue.update(op_path, "completed")
        return result

    @staticmethod
    def _now():
        return time.strftime("%Y-%m-%d %H:%M:%S")

    # ------------------------------------------------------------ session ops
    def login(self, username, password, cache_dir=None):
        """Authenticate and open a session. Returns (session_id or None, message)."""
        if not self.sessions.authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", None, "FAILED", "invalid credentials")
            return None, "Invalid username or password."
        session_id, client_id = self.sessions.register(username, cache_dir or "")
        if session_id is None:
            log_operation(username, "LOGIN_FAILED", None, "FAILED", "maximum clients reached")
            return None, "Maximum number of clients reached."
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS", "client_id={}".format(client_id))
        return session_id, "Login successful. Client ID: {}".format(client_id)

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            return False, "Not logged in."
        self.sessions.unregister(session_id)
        log_operation(session["username"], "LOGOUT", None, "SUCCESS",
                      "client_id={}".format(session["client_id"]))
        return True, "Logged out."

    # --------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        ident = "{}_{}".format(user, file_name)
        if not check_and_log(user, "create", ident, user, permission):
            raise FSError(PERMISSION_DENIED_MESSAGE)

        lock = FileLock("file_" + ident, stale_after=self.operation_timeout, wait=0,
                        error_message=BUSY_MESSAGE)
        with lock:
            if self.storage.find_replicas(user, ident):
                raise FSError("File already exists.")
            data = b""
            written = self._with_queue(
                session["client_id"], "CREATE_FILE", ident,
                lambda: self.storage.write_replicas(user, ident, data),
            )
            self._meta_update(ident, {
                "owner": user,
                "permission": permission,
                "sha256": sha256_hex(data),
                "size": 0,
                "created": self._now(),
            })
        log_operation(user, "CREATE_FILE", ident, "SUCCESS",
                      "permission={} replicas={}".format(permission, ",".join(written)))
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        found = self._resolve(user, file_name)
        if found is None:
            log_operation(user, "READ_FILE", file_name, "FAILED", "file not found")
            raise FSError(NOT_FOUND_MESSAGE)
        owner, ident = found
        level = self._permission_of(ident)
        if not check_and_log(user, "read", ident, owner, level):
            raise FSError(PERMISSION_DENIED_MESSAGE)

        # Repairs only happen when no write is in progress; otherwise read without repair.
        lock = FileLock("file_" + ident, stale_after=self.operation_timeout, wait=0)
        repair = lock.acquire()
        try:
            result = self.storage.verify_and_repair(owner, ident, self._sha_of(ident), repair=repair)
        finally:
            lock.release()

        if result["data"] is None:
            messages = {
                "UNAVAILABLE": "No storage server holding this file is available.",
                "CORRUPTED": "No valid replica of this file is available.",
            }
            message = messages.get(result["status"], NOT_FOUND_MESSAGE)
            log_operation(user, "READ_FILE", ident, "FAILED", result["status"])
            raise FSError(message)

        log_operation(user, "READ_FILE", ident, "SUCCESS", "replica_status={}".format(result["status"]))
        return result["data"].decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        found = self._resolve(user, file_name)
        if found is None:
            raise FSError(NOT_FOUND_MESSAGE)
        owner, ident = found
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the {} KB size limit.".format(self.max_file_size // 1024))
        level = self._permission_of(ident)
        if not check_and_log(user, "write", ident, owner, level):
            raise FSError(PERMISSION_DENIED_MESSAGE)

        lock = FileLock("file_" + ident, stale_after=self.operation_timeout, wait=0,
                        error_message=BUSY_MESSAGE)
        with lock:
            written = self._with_queue(
                session["client_id"], "WRITE_FILE", ident,
                lambda: self.storage.write_replicas(owner, ident, data),
            )
            self._meta_update(ident, {"sha256": sha256_hex(data), "size": len(data)})
        self._invalidate_caches(file_name)
        log_operation(user, "WRITE_FILE", ident, "SUCCESS",
                      "size={} replicas={}".format(len(data), ",".join(written)))
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        found = self._resolve(user, file_name)
        if found is None:
            raise FSError(NOT_FOUND_MESSAGE)
        owner, ident = found
        level = self._permission_of(ident)
        if not check_and_log(user, "delete", ident, owner, level):
            raise FSError(PERMISSION_DENIED_MESSAGE)

        lock = FileLock("file_" + ident, stale_after=self.operation_timeout, wait=0,
                        error_message=BUSY_MESSAGE)
        with lock:
            self._with_queue(
                session["client_id"], "DELETE_FILE", ident,
                lambda: self.storage.delete_replicas(owner, ident),
            )
            self._meta_update(ident, None)
        self._invalidate_caches(file_name)
        log_operation(user, "DELETE_FILE", ident, "SUCCESS", "owner={}".format(owner))
        return "File deleted successfully."

    def file_info(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        found = self._resolve(user, file_name)
        if found is None:
            raise FSError(NOT_FOUND_MESSAGE)
        owner, ident = found
        meta = load_file_meta().get(ident, {})
        level = meta.get("permission", "private")
        if not check_access(user, owner, level, "read"):
            raise FSError(PERMISSION_DENIED_MESSAGE)
        entry = self.storage.list_files().get(ident, {})
        return {
            "identifier": ident,
            "file": ident[len(owner) + 1:],
            "owner": owner,
            "permission": level,
            "size": meta.get("size", 0),
            "created": meta.get("created", "-"),
            "servers": sorted(entry.get("servers", [])),
        }

    def list_files(self, session_id, owner=None):
        self._session(session_id)
        files = self.storage.list_files()
        meta = load_file_meta()
        result = []
        for ident in sorted(files):
            info = files[ident]
            if owner and info["owner"] != owner:
                continue
            m = meta.get(ident, {})
            result.append({
                "identifier": ident,
                "file": info["name"],
                "owner": info["owner"],
                "permission": m.get("permission", "private"),
                "size": m.get("size", 0),
                "servers": sorted(info["servers"]),
            })
        log_operation(self.sessions.get(session_id)["username"], "LIST_FILES", owner, "SUCCESS",
                      "count={}".format(len(result)))
        return result

    def search(self, session_id, keyword):
        self._session(session_id)
        keyword_lower = keyword.lower()
        files = self.storage.list_files()
        results = []
        for ident in sorted(files):
            info = files[ident]
            if keyword_lower in info["name"].lower():
                results.append({
                    "file": info["name"],
                    "owner": info["owner"],
                    "identifier": ident,
                    "servers": sorted(info["servers"]),
                })
        log_operation(self.sessions.get(session_id)["username"], "SEARCH", keyword, "SUCCESS",
                      "matches={}".format(len(results)))
        return results

    # ------------------------------------------------------------ system ops
    def integrity(self, session_id=None):
        """Verify every replica of every file, repairing missing or corrupt copies."""
        session = self.sessions.get(session_id) if session_id else None
        user = session["username"] if session else "system"
        results = []
        files = self.storage.list_files()
        for ident in sorted(files):
            info = files[ident]
            lock = FileLock("file_" + ident, stale_after=self.operation_timeout, wait=5)
            locked = lock.acquire()
            try:
                result = self.storage.verify_and_repair(
                    info["owner"], ident, self._sha_of(ident), repair=locked)
            finally:
                lock.release()
            results.append({
                "identifier": ident,
                "file": info["name"],
                "owner": info["owner"],
                "status": result["status"],
                "replicas": result["replicas"],
            })
        log_operation(user, "INTEGRITY_CHECK", None, "SUCCESS", "files={}".format(len(results)))
        return results

    def status(self, session_id=None):
        files = self.storage.list_files()
        servers = {}
        for name in self.storage.servers:
            online = self.storage.is_online(name)
            count = 0
            if online:
                count = sum(1 for f in files.values() if name in f["servers"])
            servers[name] = {"status": "online" if online else "offline", "files": count}
        clients = [{
            "client_id": s.get("client_id"),
            "username": s.get("username"),
            "session_id": s.get("session_id", ""),
            "cache_dir": s.get("cache_dir", ""),
        } for s in self.sessions.active()]
        distribution = {ident: sorted(files[ident]["servers"]) for ident in sorted(files)}
        return {
            "clients": clients,
            "max_clients": int(self.system_config["max_clients"]),
            "servers": servers,
            "files": distribution,
        }

    def get_config(self):
        config = dict(self.system_config)
        config["storage_server_count"] = len(self.storage.servers)
        return config
