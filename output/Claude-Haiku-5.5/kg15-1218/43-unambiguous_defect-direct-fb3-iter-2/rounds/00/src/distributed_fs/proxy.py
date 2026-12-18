"""Proxy layer: authentication, permission checks, concurrency control,
operation queue records, file metadata and coordination with storage servers."""

import os
import time

from distributed_fs.auth import authenticate
from distributed_fs.config import (
    BUSY_MESSAGE,
    DEFAULT_SYSTEM,
    FILE_META_FILE,
    LOCK_WAIT_SECONDS,
    MAX_NAME_LENGTH,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SYSTEM_FILE,
    TEMP_DIR,
    ensure_layout,
)
from distributed_fs.errors import (
    AuthError,
    FileBusy,
    FileNotFound,
    FSError,
    InvalidArgument,
    MaxClientsError,
    PermissionDenied,
)
from distributed_fs.jsonstore import read_json, update_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.permissions import get_permission, is_allowed
from distributed_fs.session import get_session, list_online_sessions, register_session, remove_session
from distributed_fs.storage import StorageCluster, checksum

_INVALID_CHARS = set('/\\:*?"<>|')


def validate_file_name(name):
    if (
        not name
        or len(name) > MAX_NAME_LENGTH
        or name in (".", "..")
        or name != name.strip()
        or any(c in _INVALID_CHARS or ord(c) < 32 for c in name)
    ):
        raise InvalidArgument("Invalid file name.")


def _lock_path(identifier):
    return os.path.join(TEMP_DIR, f"{identifier}.lock")


class Proxy:
    """Single entry point used by clients for all file system operations."""

    def __init__(self):
        ensure_layout()
        self.system_config = self._load_system_config()
        self.storage = StorageCluster(self.system_config["storage_servers"])

    @staticmethod
    def _load_system_config():
        cfg = dict(DEFAULT_SYSTEM)
        cfg.update(read_json(SYSTEM_FILE, {}))
        cfg["cache_size"] = int(cfg["cache_size"])
        return cfg

    def _timeout(self):
        return float(self.system_config["operation_timeout"])

    def _user(self, session_id):
        rec = get_session(session_id)
        if rec is None:
            raise AuthError("Not logged in. Please use the login command first.")
        return rec["username"]

    # ----- operation queue records -------------------------------------------------

    @staticmethod
    def _open_queue(user, operation, target):
        os.makedirs(TEMP_DIR, exist_ok=True)
        record = {
            "client_id": f"client_{os.getpid()}",
            "user": user,
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "status": "PENDING",
            "message": "",
        }
        path = os.path.join(
            TEMP_DIR, f"queue_{time.time_ns()}_{os.getpid()}_{operation.lower()}.json"
        )
        write_json(path, record)
        return path, record

    @staticmethod
    def _close_queue(path, record, status, message):
        record["status"] = status
        record["message"] = message
        try:
            write_json(path, record)
        except OSError:
            pass

    def _run(self, user, operation, target, func, permission="-"):
        path, record = self._open_queue(user, operation, target)
        try:
            result = func()
        except FSError as exc:
            self._close_queue(path, record, "FAILED", str(exc))
            log_operation(user, operation, target, "FAILURE", permission, str(exc))
            raise
        except OSError as exc:
            message = f"Storage error: {exc}"
            self._close_queue(path, record, "FAILED", message)
            log_operation(user, operation, target, "FAILURE", permission, message)
            raise FSError(message) from exc
        self._close_queue(path, record, "OK", "success")
        log_operation(user, operation, target, "SUCCESS", permission, "-")
        return result

    # ----- session management -----------------------------------------------------

    def login(self, username, password):
        if not authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "-", "invalid credentials")
            raise AuthError("Invalid username or password.")
        session_id = register_session(username, int(self.system_config["max_clients"]))
        if session_id is None:
            log_operation(username, "LOGIN_REJECTED", "-", "FAILURE", "-", "maximum clients reached")
            raise MaxClientsError("Maximum number of clients reached.")
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", "-", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        user = self._user(session_id)
        remove_session(session_id)
        log_operation(user, "LOGOUT", "-", "SUCCESS", "-", "-")

    # ----- metadata helpers --------------------------------------------------------

    @staticmethod
    def _update_meta(identifier, **fields):
        def mutate(metas):
            if identifier in metas:
                metas[identifier].update(fields)

        update_json(FILE_META_FILE, {}, mutate)

    @staticmethod
    def _resolve(user, name):
        """Find a file by name: the user's own file first, else another user's file."""
        metas = read_json(FILE_META_FILE, {})
        own = f"{user}_{name}"
        if own in metas:
            return own, metas[own]
        matches = sorted(k for k, v in metas.items() if v.get("name") == name)
        if not matches:
            raise FileNotFound("File not found.")
        if len(matches) > 1:
            perms = read_json(PERMISSIONS_FILE, {})
            readable = [
                k for k in matches
                if is_allowed(user, metas[k]["owner"], perms.get(k, "private"), "read")
            ]
            if len(readable) == 1:
                matches = readable
            elif len(readable) > 1:
                raise InvalidArgument(
                    f"Ambiguous file name '{name}': several users have a readable file with this name."
                )
        identifier = matches[0]
        return identifier, metas[identifier]

    @staticmethod
    def _authorize_internal(user, name, operation):
        identifier, meta = Proxy._resolve(user, name)
        level = get_permission(identifier) or "private"
        allowed = is_allowed(user, meta["owner"], level, operation)
        log_operation(
            user,
            "PERMISSION_CHECK",
            identifier,
            "ALLOWED" if allowed else "DENIED",
            level,
            f"operation={operation}",
        )
        if not allowed:
            raise PermissionDenied("Permission denied.")
        return identifier, meta, level

    @staticmethod
    def _info(identifier, meta, level):
        return {
            "identifier": identifier,
            "name": meta.get("name", identifier),
            "owner": meta["owner"],
            "permission": level,
            "size": meta.get("size", 0),
            "created": meta.get("created"),
            "modified": meta.get("modified"),
            "replicas": list(meta.get("replicas", [])),
        }

    # ----- file operations --------------------------------------------------------

    def authorize(self, session_id, file_name, operation="read"):
        """Verify permission for an operation on a file and return its details."""
        user = self._user(session_id)
        validate_file_name(file_name)
        identifier, meta, level = self._authorize_internal(user, file_name, operation)
        return self._info(identifier, meta, level)

    def create_file(self, session_id, file_name, permission):
        user = self._user(session_id)
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise InvalidArgument("Invalid permission. Use one of: full, writable, readonly, private.")
        identifier = f"{user}_{file_name}"

        def action():
            lock = FileLock(_lock_path(identifier), stale_after=self._timeout())
            if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
                raise FileBusy(BUSY_MESSAGE)
            try:
                if identifier in read_json(FILE_META_FILE, {}):
                    raise FSError("File already exists.")
                data = b""
                replicas = self.storage.write_replicas(user, identifier, data)
                now = time.time()
                entry = {
                    "owner": user,
                    "name": file_name,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": checksum(data),
                    "replicas": replicas,
                }
                update_json(FILE_META_FILE, {}, lambda m: m.__setitem__(identifier, entry))
                update_json(PERMISSIONS_FILE, {}, lambda p: p.__setitem__(identifier, permission))
            finally:
                lock.release()
            return identifier

        return self._run(user, "CREATE_FILE", file_name, action, permission)

    def read_file(self, session_id, file_name):
        """Return the content of a file (str). Used by the client on cache misses."""
        user = self._user(session_id)
        validate_file_name(file_name)

        def action():
            identifier, meta, level = self._authorize_internal(user, file_name, "read")
            lock = FileLock(_lock_path(identifier), shared=True)
            if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
                raise FileBusy(BUSY_MESSAGE)
            try:
                data, repaired = self.storage.read_verified(
                    meta["owner"], identifier, meta["checksum"]
                )
            finally:
                lock.release()
            if repaired:
                replicas = sorted(set(meta.get("replicas", [])) | set(repaired))
                self._update_meta(identifier, replicas=replicas)
                log_operation(
                    user, "RECOVER_REPLICA", identifier, "SUCCESS", level,
                    "restored on " + ", ".join(repaired),
                )
            return data.decode("utf-8", errors="replace")

        return self._run(user, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        user = self._user(session_id)
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > int(self.system_config["max_file_size"]):
            raise InvalidArgument("File exceeds the 500KB size limit.")

        def action():
            identifier, meta, _level = self._authorize_internal(user, file_name, "write")
            lock = FileLock(_lock_path(identifier), stale_after=self._timeout())
            if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
                raise FileBusy(BUSY_MESSAGE)
            try:
                replicas = self.storage.write_replicas(meta["owner"], identifier, data)
                self._update_meta(
                    identifier,
                    size=len(data),
                    checksum=checksum(data),
                    modified=time.time(),
                    replicas=replicas,
                )
            finally:
                lock.release()
            return identifier

        return self._run(user, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        user = self._user(session_id)
        validate_file_name(file_name)

        def action():
            identifier, meta, _level = self._authorize_internal(user, file_name, "delete")
            lock = FileLock(_lock_path(identifier), stale_after=self._timeout())
            if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
                raise FileBusy(BUSY_MESSAGE)
            try:
                self.storage.delete_replicas(meta["owner"], identifier)
                update_json(FILE_META_FILE, {}, lambda m: m.pop(identifier, None))
                update_json(PERMISSIONS_FILE, {}, lambda p: p.pop(identifier, None))
            finally:
                lock.release()
            return identifier

        return self._run(user, "DELETE_FILE", file_name, action)

    def search(self, session_id, keyword):
        """Search storage server locations for readable files matching the keyword."""
        user = self._user(session_id)

        def action():
            metas = read_json(FILE_META_FILE, {})
            perms = read_json(PERMISSIONS_FILE, {})
            needle = keyword.lower()
            results = []
            for identifier, servers in self.storage.scan().items():
                meta = metas.get(identifier)
                if meta is None:
                    continue
                name = meta.get("name", identifier)
                if needle not in name.lower() and needle not in identifier.lower():
                    continue
                level = perms.get(identifier, "private")
                if not is_allowed(user, meta["owner"], level, "read"):
                    continue
                results.append({
                    "identifier": identifier,
                    "name": name,
                    "owner": meta["owner"],
                    "permission": level,
                    "locations": servers,
                })
            return sorted(results, key=lambda r: r["identifier"])

        return self._run(user, "SEARCH", keyword, action)

    def list_files(self, session_id, owner=None):
        """List files of a user with their current replica distribution."""
        user = self._user(session_id)
        target = owner or user

        def action():
            metas = read_json(FILE_META_FILE, {})
            perms = read_json(PERMISSIONS_FILE, {})
            rows = []
            for identifier in sorted(metas):
                meta = metas[identifier]
                if meta["owner"] != target:
                    continue
                level = perms.get(identifier, "private")
                if not is_allowed(user, target, level, "read"):
                    continue
                rows.append({
                    "identifier": identifier,
                    "name": meta.get("name", identifier),
                    "owner": target,
                    "permission": level,
                    "size": meta.get("size", 0),
                    "locations": self.storage.presence(target, identifier),
                })
            return rows

        return self._run(user, "LIST_FILES", target, action)

    def integrity_check(self, session_id):
        """Verify every file on every replica, restoring damaged copies when possible."""
        user = self._user(session_id)

        def action():
            results = []
            metas = read_json(FILE_META_FILE, {})
            for identifier in sorted(metas):
                meta = metas[identifier]
                row = {
                    "identifier": identifier,
                    "name": meta.get("name", identifier),
                    "owner": meta["owner"],
                }
                lock = FileLock(_lock_path(identifier), stale_after=self._timeout())
                if not lock.acquire(timeout=LOCK_WAIT_SECONDS):
                    row.update(state="busy", before={}, after={}, repaired=[])
                    results.append(row)
                    continue
                try:
                    res = self.storage.repair(meta["owner"], identifier, meta["checksum"])
                finally:
                    lock.release()
                if res["repaired"]:
                    replicas = [s for s, st in res["after"].items() if st == "ok"]
                    self._update_meta(identifier, replicas=replicas)
                    log_operation(
                        user, "RECOVER_REPLICA", identifier, "SUCCESS", "-",
                        "restored on " + ", ".join(res["repaired"]),
                    )
                row.update(
                    state=res["state"],
                    before=res["before"],
                    after=res["after"],
                    repaired=res["repaired"],
                )
                results.append(row)
            return results

        return self._run(user, "INTEGRITY_CHECK", "*", action)

    # ----- system information -----------------------------------------------------

    def system_status(self):
        sessions = list_online_sessions()
        metas = read_json(FILE_META_FILE, {})
        files = []
        for identifier in sorted(metas):
            meta = metas[identifier]
            files.append({
                "identifier": identifier,
                "owner": meta["owner"],
                "locations": self.storage.presence(meta["owner"], identifier),
            })
        return {
            "max_clients": int(self.system_config["max_clients"]),
            "active_clients": [
                {
                    "client_id": s.get("client_id"),
                    "username": s.get("username"),
                    "pid": s.get("pid"),
                    "login_time": s.get("login_time"),
                }
                for s in sessions
            ],
            "servers": self.storage.server_status(),
            "files": files,
        }

    def config_summary(self):
        return {
            "storage_servers": len(self.system_config["storage_servers"]),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.system_config["operation_timeout"],
        }
