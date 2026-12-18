"""Proxy server: coordinates authentication, permissions, locking,
storage, caching invalidation, logging and system management."""
import os
import shutil
import time

from .errors import FSError
from .filelock import ResourceLock
from .opqueue import OperationQueue
from .opslog import log_operation
from .paths import (CLIENTS_DIR, LOGS_DIR, MAX_CLIENTS, MAX_FILE_SIZE,
                    OPERATION_TIMEOUT, PERMISSION_LEVELS, SERVER_NAMES,
                    SERVERS_DIR, ensure_dirs)
from .permissions import (DEFAULT_LEVEL, DELETE, READ, WRITE, all_levels,
                          get_level, is_allowed, remove_level, set_level,
                          verify_access)
from .sessions import SessionManager
from .settings import ensure_default_configs, load_system_config, load_users
from .storage import MetadataStore, StorageCluster, checksum

BUSY_MESSAGE = "File is being written by another process, please retry later."
READ_WAIT = 3.0


class Proxy:
    def __init__(self):
        ensure_dirs()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.storage = StorageCluster(SERVER_NAMES)
        self.metadata = MetadataStore()
        self.sessions = SessionManager(self.system_config.get("max_clients", MAX_CLIENTS))
        self.queue = OperationQueue()
        self.timeout = float(self.system_config.get("operation_timeout", OPERATION_TIMEOUT))
        self.max_file_size = int(self.system_config.get("max_file_size", MAX_FILE_SIZE))

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        rec = self.sessions.get(session_id)
        if rec is None:
            raise FSError("Session is invalid or expired. Please login again.")
        return rec["username"], rec["client_id"]

    @staticmethod
    def _check_name(file_name):
        if (not isinstance(file_name, str) or not file_name or file_name in (".", "..")
                or any(ch in file_name for ch in '/\\:*?"<>|')
                or file_name != file_name.strip()):
            raise FSError("Invalid file name.")

    def _resolve(self, username, file_name):
        """Own file first, otherwise another user's file of the same name."""
        meta = self.metadata.read()
        own = f"{username}_{file_name}"
        if own in meta:
            return own, meta[own]
        others = sorted(key for key, value in meta.items() if value.get("name") == file_name)
        if others:
            return others[0], meta[others[0]]
        return None, None

    def _authorize(self, username, file_name, operation):
        identifier, meta = self._resolve(username, file_name)
        if identifier is None:
            raise FSError("File not found.")
        verify_access(username, identifier, meta["owner"], operation)
        return identifier, meta

    @staticmethod
    def _lock_file(identifier, exclusive=True, wait=0.0):
        lock = ResourceLock(f"file_{identifier}", exclusive=exclusive, wait=wait,
                            timeout=OPERATION_TIMEOUT)
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        return lock

    def _queued(self, client_id, username, op, target, fn, success_detail=""):
        """Run an operation through the temp/ operation queue."""
        path = self.queue.submit(client_id, username, op, target)
        try:
            self.queue.wait_turn(path, target, self.timeout)
            result = fn()
        except FSError as exc:
            self.queue.complete(path, "failed", exc.message)
            log_operation(username, op, target, "FAILED", exc.message)
            raise
        self.queue.complete(path, "completed", result)
        log_operation(username, op, target, "SUCCESS", success_detail)
        return result

    def _invalidate_caches(self, file_name):
        """Remove stale copies of a file from every client's local cache."""
        if not os.path.isdir(CLIENTS_DIR):
            return
        for client_dir in os.listdir(CLIENTS_DIR):
            path = os.path.join(CLIENTS_DIR, client_dir, "cache", file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    # ------------------------------------------------------- authentication
    def login(self, username, password):
        client_id = f"client_{os.getpid()}"
        path = self.queue.submit(client_id, username, "LOGIN", "-")
        try:
            users = load_users()
            if username not in users:
                log_operation(username, "LOGIN_FAILED", "-", "FAILED", "unknown user")
                raise FSError("User does not exist.")
            stored = users[username]
            stored_password = stored.get("password") if isinstance(stored, dict) else stored
            if stored_password != password:
                log_operation(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
                raise FSError("Incorrect password.")
            try:
                session_id = self.sessions.create(username)
            except FSError as exc:
                log_operation(username, "LOGIN_FAILED", "-", "FAILED", exc.message)
                raise
        except FSError as exc:
            self.queue.complete(path, "failed", exc.message)
            raise
        self.queue.complete(path, "completed", "Login successful.")
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username, client_id = self._session(session_id)
        path = self.queue.submit(client_id, username, "LOGOUT", "-")
        self.sessions.remove(session_id)
        self.queue.complete(path, "completed", "Logged out.")
        log_operation(username, "LOGOUT", "-", "SUCCESS", "")
        return "Logged out."

    # ----------------------------------------------------------- file access
    def authorize_read(self, session_id, file_name):
        """Verify read permission for a file and return its identifier."""
        username, _ = self._session(session_id)
        try:
            self._check_name(file_name)
            identifier, _meta = self._authorize(username, file_name, READ)
        except FSError as exc:
            log_operation(username, "READ_FILE", file_name, "FAILED", exc.message)
            raise
        return identifier

    def read_file(self, session_id, file_name):
        username, client_id = self._session(session_id)
        path = self.queue.submit(client_id, username, "READ_FILE", file_name)
        try:
            self._check_name(file_name)
            identifier, meta = self._authorize(username, file_name, READ)
            lock = self._lock_file(identifier, exclusive=False, wait=READ_WAIT)
            try:
                content, repaired = self.storage.read_content(
                    meta["owner"], identifier, meta.get("checksum"))
            finally:
                lock.release()
        except FSError as exc:
            self.queue.complete(path, "failed", exc.message)
            log_operation(username, "READ_FILE", file_name, "FAILED", exc.message)
            raise
        self.queue.complete(path, "completed", "read")
        detail = f"owner={meta['owner']} source=storage"
        if repaired:
            detail += f" recovered={','.join(repaired)}"
        log_operation(username, "READ_FILE", file_name, "SUCCESS", detail)
        return content

    def create_file(self, session_id, file_name, permission):
        username, client_id = self._session(session_id)
        return self._queued(
            client_id, username, "CREATE_FILE", file_name,
            lambda: self._do_create(username, file_name, permission))

    def _do_create(self, username, file_name, permission):
        self._check_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        identifier = f"{username}_{file_name}"
        lock = self._lock_file(identifier, exclusive=True, wait=0.0)
        try:
            if identifier in self.metadata.read():
                raise FSError("File already exists.")
            digest = checksum("")
            self.storage.write_replicas(username, identifier, "")
            now = time.time()
            entry = {
                "owner": username,
                "name": file_name,
                "identifier": identifier,
                "size": 0,
                "checksum": digest,
                "created": now,
                "modified": now,
                "replicas": list(SERVER_NAMES),
            }

            def add(data):
                if identifier in data:
                    raise FSError("File already exists.")
                data[identifier] = entry

            self.metadata.update(add)
            set_level(identifier, permission)
        finally:
            lock.release()
        return "File created successfully."

    def write_file(self, session_id, file_name, content):
        username, client_id = self._session(session_id)
        return self._queued(
            client_id, username, "WRITE_FILE", file_name,
            lambda: self._do_write(username, file_name, content))

    def _do_write(self, username, file_name, content):
        self._check_name(file_name)
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        identifier, meta = self._authorize(username, file_name, WRITE)
        lock = self._lock_file(identifier, exclusive=True, wait=0.0)
        try:
            digest = checksum(content)
            self.storage.write_replicas(meta["owner"], identifier, content)
            now = time.time()

            def update(data):
                if identifier in data:
                    data[identifier].update(size=size, checksum=digest, modified=now)

            self.metadata.update(update)
        finally:
            lock.release()
        self._invalidate_caches(file_name)
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        username, client_id = self._session(session_id)
        return self._queued(
            client_id, username, "DELETE_FILE", file_name,
            lambda: self._do_delete(username, file_name))

    def _do_delete(self, username, file_name):
        self._check_name(file_name)
        identifier, meta = self._authorize(username, file_name, DELETE)
        lock = self._lock_file(identifier, exclusive=True, wait=0.0)
        try:
            self.storage.delete_replicas(meta["owner"], identifier)
            self.metadata.update(lambda data: data.pop(identifier, None))
            remove_level(identifier)
        finally:
            lock.release()
        self._invalidate_caches(file_name)
        return "File deleted successfully."

    def search(self, session_id, keyword):
        username, _ = self._session(session_id)
        keyword = (keyword or "").lower()
        meta = self.metadata.read()
        scan = self.storage.scan()
        levels = all_levels()
        results = []
        for identifier in sorted(set(meta) | set(scan)):
            info = meta.get(identifier)
            owner = info["owner"] if info else scan[identifier]["owner"]
            if info:
                name = info["name"]
            elif identifier.startswith(owner + "_"):
                name = identifier[len(owner) + 1:]
            else:
                name = identifier
            if keyword and keyword not in name.lower() and keyword not in identifier.lower():
                continue
            level = levels.get(identifier, DEFAULT_LEVEL)
            if not is_allowed(username, owner, level, READ):
                continue
            results.append({
                "identifier": identifier,
                "name": name,
                "owner": owner,
                "permission": level,
                "locations": self.storage.distribution(identifier, scan),
            })
        log_operation(username, "SEARCH_FILE", keyword or "*", "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        username, _ = self._session(session_id)
        target = owner or username
        if target not in load_users():
            raise FSError(f"Unknown user: {target}.")
        meta = self.metadata.read()
        scan = self.storage.scan()
        levels = all_levels()
        items = []
        for identifier in sorted(meta):
            info = meta[identifier]
            if info.get("owner") != target:
                continue
            level = levels.get(identifier, DEFAULT_LEVEL)
            if not is_allowed(username, target, level, READ):
                continue
            items.append({
                "identifier": identifier,
                "name": info.get("name", identifier),
                "owner": target,
                "permission": level,
                "size": info.get("size", 0),
                "locations": self.storage.distribution(identifier, scan),
            })
        log_operation(username, "LIST_FILES", target, "SUCCESS", f"files={len(items)}")
        return items

    # ------------------------------------------------------ integrity & status
    def integrity_check(self, session_id=None):
        username = self._session(session_id)[0] if session_id else "system"
        meta = self.metadata.read()
        report = []
        for identifier in sorted(meta):
            info = meta[identifier]
            owner = info["owner"]
            expected = info.get("checksum")
            statuses = self.storage.integrity(owner, identifier, expected)
            if any(state != "OK" for state in statuses.values()):
                try:
                    lock = self._lock_file(identifier, exclusive=True, wait=0.0)
                except FSError:
                    report.append({"identifier": identifier, "owner": owner,
                                   "statuses": statuses, "consistent": False,
                                   "note": "file is locked by another process"})
                    continue
                try:
                    good = self.storage.read_good(owner, identifier, expected)
                    if good is not None:
                        for server in self.storage.repair(owner, identifier, good):
                            statuses[server] = "RECOVERED"
                finally:
                    lock.release()
            consistent = all(state in ("OK", "RECOVERED") for state in statuses.values())
            report.append({"identifier": identifier, "owner": owner,
                           "statuses": statuses, "consistent": consistent, "note": ""})
        log_operation(username, "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(report)}")
        return report

    def status(self):
        meta = self.metadata.read()
        scan = self.storage.scan()
        servers = {s: ("ONLINE" if self.storage.is_healthy(s) else "OFFLINE") for s in SERVER_NAMES}
        clients = [{"client_id": r.get("client_id"), "username": r.get("username"),
                    "status": r.get("status", "online")} for r in self.sessions.active()]
        files = []
        for identifier in sorted(set(meta) | set(scan)):
            owner = meta[identifier]["owner"] if identifier in meta else scan[identifier]["owner"]
            files.append({
                "identifier": identifier,
                "owner": owner,
                "locations": self.storage.distribution(identifier, scan),
            })
        return {"clients": clients, "servers": servers, "files": files,
                "max_clients": self.sessions.max_clients}

    def config_info(self):
        return {
            "storage_servers": len(SERVER_NAMES),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.timeout),
            "max_file_size": self.max_file_size,
        }

    # ------------------------------------------------------ system management
    def init_system(self):
        ensure_dirs()
        ensure_default_configs()
        return "System initialized."

    def cleanup_system(self):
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
        ensure_dirs()
        ensure_default_configs()
        log_operation("system", "CLEANUP", "all", "SUCCESS", "")
        return "System cleaned up."
