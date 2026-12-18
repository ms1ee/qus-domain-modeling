"""Proxy server: the single entry point through which clients reach the storage servers."""

import os
import re
import shutil
import time
import uuid

from distributed_fs import config
from distributed_fs.config import (
    CLIENTS_DIR,
    FILE_INDEX_FILE,
    LOGS_DIR,
    MAX_FILE_BYTES,
    META_LOCK,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
    SESSIONS_LOCK,
    TEMP_DIR,
    hash_password,
)
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.locks import FileLock, locked
from distributed_fs.logger import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.permissions import OP_DELETE, OP_READ, OP_WRITE, is_allowed
from distributed_fs.storage import StorageManager, sha256_text

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
BUSY_WRITE_MESSAGE = "File is being written by another process. Please retry later."
BUSY_SYSTEM_MESSAGE = "System is busy. Please retry later."
NOT_LOGGED_IN_MESSAGE = "Not logged in. Please use the login command first."
FILE_NOT_FOUND_MESSAGE = "File not found."
READ_ATTEMPTS = 3


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class Proxy:
    """Handles sessions, permissions, metadata, caching hints and storage access."""

    def __init__(self):
        config.ensure_structure()
        self.system_config = config.load_system_config()
        self._apply_config()

    def _apply_config(self):
        cfg = self.system_config
        self.storage = StorageManager(cfg)
        self.queue = OperationQueue()
        self.timeout = float(cfg.get("operation_timeout", 30))
        self.lock_wait = float(cfg.get("lock_wait", 5))
        self.max_clients = int(cfg.get("max_clients", 3))
        self.max_file_bytes = min(int(cfg.get("max_file_size", MAX_FILE_BYTES)), MAX_FILE_BYTES)
        self.disk_limit = int(cfg.get("disk_limit", 100 * 1024 * 1024))

    def initialize(self):
        """Create the directory structure and default configuration."""
        config.ensure_structure()
        self.system_config = config.load_system_config()
        self._apply_config()
        log_operation("system", "INIT", "-", "SUCCESS")

    # ------------------------------------------------------------------ helpers

    def _read_sessions(self):
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _session(self, session_id):
        info = self._read_sessions().get(session_id) if session_id else None
        if not isinstance(info, dict) or info.get("status") != "online":
            raise FSError(NOT_LOGGED_IN_MESSAGE)
        if not _pid_alive(info.get("pid")):
            raise FSError(NOT_LOGGED_IN_MESSAGE)
        return info

    def _load_index(self):
        data = read_json(FILE_INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def _load_perms(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _resolve(index, username, file_name):
        """Own file of that name first, otherwise another user's file of that name."""
        own = "%s_%s" % (username, file_name)
        if own in index:
            return own
        for identifier in sorted(index):
            if index[identifier].get("file_name") == file_name:
                return identifier
        return None

    @staticmethod
    def _resource_lock(identifier):
        return os.path.join(TEMP_DIR, "%s.lock" % identifier)

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
            raise FSError(
                "Invalid file name. Use letters, digits, '.', '_' or '-' "
                "(start with a letter or digit, max 100 characters)."
            )

    def _validate_content(self, content):
        if len(content.encode("utf-8")) > self.max_file_bytes:
            raise FSError("File exceeds the maximum size of 500KB.")

    def _check_access(self, username, identifier, meta, operation, perms):
        level = perms.get(identifier, "private")
        is_owner = meta.get("owner") == username
        allowed = is_allowed(level, operation, is_owner)
        log_operation(
            username,
            "PERMISSION_CHECK",
            identifier,
            "ALLOWED" if allowed else "DENIED",
            "operation=%s permission=%s owner=%s" % (operation, level, meta.get("owner")),
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _describe(self, identifier, meta, perms):
        owner = meta["owner"]
        return {
            "identifier": identifier,
            "file_name": meta.get("file_name"),
            "owner": owner,
            "permission": perms.get(identifier, "private"),
            "size": meta.get("size", 0),
            "checksum": meta.get("checksum"),
            "created": meta.get("created"),
            "modified": meta.get("modified"),
            "version": meta.get("version", 1),
            "replicas": self.storage.replica_locations(owner, identifier),
        }

    def _run(self, session_id, operation, target, func, queued=True, logged=True):
        """Run a file operation with session validation, queueing and logging."""
        info = self._session(session_id)
        username = info["username"]
        qpath = None
        if queued:
            qpath = self.queue.enqueue(info.get("client_id", "-"), username, operation, target)
        try:
            result = func(username)
        except FSError as exc:
            if logged:
                log_operation(username, operation, target, "FAILED", str(exc))
            if qpath:
                self.queue.complete(qpath, "FAILED", str(exc))
            raise
        if logged:
            log_operation(username, operation, target, "SUCCESS")
        if qpath:
            self.queue.complete(qpath, "DONE")
        return result

    def _heal(self, username, identifier, meta, content):
        """Recover damaged or missing replicas from a verified copy, if the file is idle."""
        lock = FileLock(self._resource_lock(identifier), self.timeout)
        if not lock.acquire(0.0):
            return
        try:
            current = self._load_index().get(identifier)
            if current is None or current.get("checksum") != meta.get("checksum"):
                return
            recovered = self.storage.repair(meta["owner"], identifier, meta["checksum"], content)
            if recovered:
                log_operation(
                    username,
                    "RECOVER_REPLICA",
                    identifier,
                    "SUCCESS",
                    "servers=%s" % ",".join(recovered),
                )
        finally:
            lock.release()

    # ----------------------------------------------------------- session control

    def login(self, username, password):
        """Authenticate a user and register a session. Returns the session ID."""
        expected = config.load_users().get(username)
        if expected is None or expected != hash_password(password):
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")

        session_id = uuid.uuid4().hex
        pid = os.getpid()
        client_id = "client_%d" % pid
        accepted = False
        with locked(SESSIONS_LOCK, self.timeout, self.lock_wait, BUSY_SYSTEM_MESSAGE):
            data = read_json(SESSIONS_FILE, {"sessions": {}})
            sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
            if not isinstance(sessions, dict):
                sessions = {}
            # Remove sessions whose client process has terminated.
            dead = [
                sid for sid, info in sessions.items()
                if not isinstance(info, dict) or not _pid_alive(info.get("pid"))
            ]
            for sid in dead:
                del sessions[sid]
            if len(sessions) < self.max_clients:
                accepted = True
                sessions[session_id] = {
                    "client_id": client_id,
                    "pid": pid,
                    "username": username,
                    "status": "online",
                    "login_time": _now(),
                }
            write_json_atomic(SESSIONS_FILE, {"sessions": sessions})

        if not accepted:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "maximum clients reached")
            raise FSError("Maximum number of clients reached.")
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", "session=%s" % session_id[:8])
        return session_id

    def logout(self, session_id):
        info = self._session(session_id)
        with locked(SESSIONS_LOCK, self.timeout, self.lock_wait, BUSY_SYSTEM_MESSAGE):
            data = read_json(SESSIONS_FILE, {"sessions": {}})
            sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
            if not isinstance(sessions, dict):
                sessions = {}
            sessions.pop(session_id, None)
            write_json_atomic(SESSIONS_FILE, {"sessions": sessions})
        log_operation(info["username"], "LOGOUT", "-", "SUCCESS", "session=%s" % session_id[:8])

    # ---------------------------------------------------------------- file API

    def create_file(self, session_id, file_name, permission):
        def op(username):
            self._validate_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError(
                    "Invalid permission level. Use one of: %s." % ", ".join(PERMISSION_LEVELS)
                )
            identifier = "%s_%s" % (username, file_name)
            with locked(self._resource_lock(identifier), self.timeout, 0.0, BUSY_WRITE_MESSAGE):
                with locked(META_LOCK, self.timeout, self.lock_wait, BUSY_SYSTEM_MESSAGE):
                    index = self._load_index()
                    perms = self._load_perms()
                    if identifier in index:
                        raise FSError("File already exists.")
                    replicas = self.storage.write_replicas(username, identifier, "")
                    now = _now()
                    index[identifier] = {
                        "owner": username,
                        "file_name": file_name,
                        "created": now,
                        "modified": now,
                        "size": 0,
                        "checksum": sha256_text(""),
                        "version": 1,
                        "replicas": replicas,
                    }
                    perms[identifier] = permission
                    write_json_atomic(FILE_INDEX_FILE, index)
                    write_json_atomic(PERMISSIONS_FILE, perms)
            return None

        return self._run(session_id, "CREATE_FILE", file_name, op)

    def read_file(self, session_id, file_name):
        """Return the text content of a file the user may read."""
        def op(username):
            self._validate_name(file_name)
            last_error = None
            for _ in range(READ_ATTEMPTS):
                index = self._load_index()
                perms = self._load_perms()
                identifier = self._resolve(index, username, file_name)
                if identifier is None:
                    raise FSError(FILE_NOT_FOUND_MESSAGE)
                meta = index[identifier]
                self._check_access(username, identifier, meta, OP_READ, perms)
                try:
                    content = self.storage.read_content(meta["owner"], identifier, meta["checksum"])
                except FSError as exc:
                    last_error = exc
                    time.sleep(0.05)
                    continue
                self._heal(username, identifier, meta, content)
                return content
            raise last_error

        return self._run(session_id, "READ_FILE", file_name, op, queued=False)

    def write_file(self, session_id, file_name, content):
        """Replace the content of a file the user may write."""
        def op(username):
            self._validate_name(file_name)
            self._validate_content(content)
            identifier = self._resolve(self._load_index(), username, file_name)
            if identifier is None:
                raise FSError(FILE_NOT_FOUND_MESSAGE)
            with locked(self._resource_lock(identifier), self.timeout, 0.0, BUSY_WRITE_MESSAGE):
                with locked(META_LOCK, self.timeout, self.lock_wait, BUSY_SYSTEM_MESSAGE):
                    index = self._load_index()
                    perms = self._load_perms()
                    meta = index.get(identifier)
                    if meta is None:
                        raise FSError(FILE_NOT_FOUND_MESSAGE)
                    self._check_access(username, identifier, meta, OP_WRITE, perms)
                    size = len(content.encode("utf-8"))
                    others = sum(m.get("size", 0) for k, m in index.items() if k != identifier)
                    if (others + size) * len(self.storage.replica_servers) > self.disk_limit:
                        raise FSError("Storage space limit exceeded.")
                    replicas = self.storage.write_replicas(meta["owner"], identifier, content)
                    meta.update(
                        size=size,
                        checksum=sha256_text(content),
                        version=int(meta.get("version", 0)) + 1,
                        modified=_now(),
                        replicas=replicas,
                    )
                    write_json_atomic(FILE_INDEX_FILE, index)
            return None

        return self._run(session_id, "WRITE_FILE", file_name, op)

    def delete_file(self, session_id, file_name):
        def op(username):
            self._validate_name(file_name)
            identifier = self._resolve(self._load_index(), username, file_name)
            if identifier is None:
                raise FSError(FILE_NOT_FOUND_MESSAGE)
            with locked(self._resource_lock(identifier), self.timeout, 0.0, BUSY_WRITE_MESSAGE):
                with locked(META_LOCK, self.timeout, self.lock_wait, BUSY_SYSTEM_MESSAGE):
                    index = self._load_index()
                    perms = self._load_perms()
                    meta = index.get(identifier)
                    if meta is None:
                        raise FSError(FILE_NOT_FOUND_MESSAGE)
                    self._check_access(username, identifier, meta, OP_DELETE, perms)
                    self.storage.delete_replicas(meta["owner"], identifier)
                    del index[identifier]
                    perms.pop(identifier, None)
                    write_json_atomic(FILE_INDEX_FILE, index)
                    write_json_atomic(PERMISSIONS_FILE, perms)
            return None

        return self._run(session_id, "DELETE_FILE", file_name, op)

    def get_file_info(self, session_id, file_name):
        """Return metadata (owner, permission, size, checksum, replicas...) of a readable file."""
        def op(username):
            self._validate_name(file_name)
            index = self._load_index()
            perms = self._load_perms()
            identifier = self._resolve(index, username, file_name)
            if identifier is None:
                raise FSError(FILE_NOT_FOUND_MESSAGE)
            meta = index[identifier]
            self._check_access(username, identifier, meta, OP_READ, perms)
            return self._describe(identifier, meta, perms)

        return self._run(session_id, "FILE_INFO", file_name, op, queued=False, logged=False)

    def list_files(self, session_id, owner=None):
        """List the files of a user (default: the current user) that the caller may read."""
        def op(username):
            target = owner or username
            index = self._load_index()
            perms = self._load_perms()
            result = []
            for identifier in sorted(index):
                meta = index[identifier]
                if meta.get("owner") != target:
                    continue
                level = perms.get(identifier, "private")
                if not is_allowed(level, OP_READ, meta.get("owner") == username):
                    continue
                result.append(self._describe(identifier, meta, perms))
            return result

        return self._run(session_id, "LIST_FILES", owner or "-", op, queued=False, logged=False)

    def search(self, session_id, keyword):
        """Search file names across all storage server locations."""
        def op(username):
            needle = (keyword or "").lower()
            index = self._load_index()
            perms = self._load_perms()
            results = []
            for identifier in sorted(index):
                meta = index[identifier]
                if needle not in str(meta.get("file_name", "")).lower():
                    continue
                level = perms.get(identifier, "private")
                if not is_allowed(level, OP_READ, meta.get("owner") == username):
                    continue
                results.append(self._describe(identifier, meta, perms))
            return results

        return self._run(session_id, "SEARCH_FILES", keyword, op, queued=False, logged=False)

    def integrity_check(self, session_id):
        """Verify existence and content of all replicas and repair damaged copies."""
        def op(username):
            report = []
            for identifier in sorted(self._load_index()):
                lock = FileLock(self._resource_lock(identifier), self.timeout)
                if not lock.acquire(self.lock_wait):
                    report.append({
                        "identifier": identifier,
                        "file_name": identifier,
                        "owner": None,
                        "replicas": {},
                        "consistent": False,
                        "valid": True,
                        "repaired": [],
                        "note": "busy",
                    })
                    continue
                try:
                    meta = self._load_index().get(identifier)
                    if meta is None:
                        continue
                    result = self.storage.check_integrity(meta["owner"], identifier, meta["checksum"])
                finally:
                    lock.release()
                entry = dict(result)
                entry.update(
                    identifier=identifier,
                    file_name=meta.get("file_name"),
                    owner=meta.get("owner"),
                    note=None,
                )
                report.append(entry)
                if result["repaired"]:
                    log_operation(
                        username,
                        "REPAIR_REPLICA",
                        identifier,
                        "SUCCESS",
                        "servers=%s" % ",".join(result["repaired"]),
                    )
            return report

        return self._run(session_id, "INTEGRITY_CHECK", "-", op, queued=False)

    # ------------------------------------------------------------ system API

    def system_status(self):
        """Return active clients, storage server status and file distribution."""
        active = []
        for sid, info in sorted(self._read_sessions().items()):
            if not isinstance(info, dict):
                continue
            if info.get("status") != "online" or not _pid_alive(info.get("pid")):
                continue
            active.append({
                "session_id": sid[:8],
                "client_id": info.get("client_id"),
                "username": info.get("username"),
                "login_time": info.get("login_time"),
            })
        index = self._load_index()
        distribution = []
        for identifier in sorted(index):
            meta = index[identifier]
            distribution.append({
                "identifier": identifier,
                "file_name": meta.get("file_name"),
                "owner": meta.get("owner"),
                "replicas": self.storage.replica_locations(meta.get("owner"), identifier),
            })
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "servers": self.storage.health_report(),
            "distribution": distribution,
        }

    def cleanup(self):
        """Delete all user data (servers/, clients/, logs/) and keep config/ intact."""
        with locked(META_LOCK, self.timeout, self.lock_wait, BUSY_SYSTEM_MESSAGE):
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
            write_json_atomic(FILE_INDEX_FILE, {})
            write_json_atomic(PERMISSIONS_FILE, {})
        config.ensure_structure()
        self.system_config = config.load_system_config()
        self._apply_config()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
