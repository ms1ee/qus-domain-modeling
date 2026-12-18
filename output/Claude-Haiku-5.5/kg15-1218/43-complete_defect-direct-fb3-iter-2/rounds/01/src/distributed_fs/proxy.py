"""Proxy server: authentication, sessions, permissions, routing and replication."""

import contextlib
import os
import shutil
import time
import uuid

from .config import (
    CLIENTS_DIR,
    LOGS_DIR,
    METADATA_FILE,
    METADATA_LOCK,
    NAME_PATTERN,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    PERMISSIONS_LOCK,
    SERVERS_DIR,
    SESSIONS_FILE,
    SESSIONS_LOCK,
    TEMP_DIR,
    USERS_FILE,
    ensure_config_files,
    ensure_directories,
    file_identifier,
    load_system_config,
    read_json,
    server_dir,
    write_json,
)
from .errors import FSError
from .locking import FileLock, locked_update
from .logger import log_operation, log_permission_check
from .permissions import can_access
from .storage import StorageManager, sha256_hex


def _pid_alive(pid):
    if not isinstance(pid, int):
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


def _set_fields(meta, identifier, **fields):
    if identifier in meta:
        meta[identifier].update(fields)
    return None


def _remove_entry(meta, identifier):
    meta.pop(identifier, None)
    return None


def _set_permission(perms, identifier, level):
    perms[identifier] = level
    return None


def _remove_permission(perms, identifier):
    perms.pop(identifier, None)
    return None


class Proxy:
    def __init__(self):
        ensure_directories()
        ensure_config_files()
        self.system_config = load_system_config()
        ensure_directories(self.system_config["servers"])
        self.storage = StorageManager(self.system_config["servers"])
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _update_sessions(self, mutator):
        return locked_update(
            SESSIONS_FILE,
            SESSIONS_LOCK,
            mutator,
            {"sessions": {}},
            self.timeout,
            "Session table is busy, please retry later.",
        )

    def _update_metadata(self, mutator):
        return locked_update(
            METADATA_FILE,
            METADATA_LOCK,
            mutator,
            {},
            self.timeout,
            "File metadata is busy, please retry later.",
        )

    def _update_permissions(self, mutator):
        return locked_update(
            PERMISSIONS_FILE,
            PERMISSIONS_LOCK,
            mutator,
            {},
            self.timeout,
            "Permission table is busy, please retry later.",
        )

    def _active_sessions(self):
        sessions = read_json(SESSIONS_FILE, {}).get("sessions", {})
        return {sid: info for sid, info in sessions.items() if _pid_alive(info.get("pid"))}

    def _user_for_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        info = read_json(SESSIONS_FILE, {}).get("sessions", {}).get(session_id)
        if info is None:
            raise FSError("Session is not valid. Please login again.")
        return info["username"]

    @staticmethod
    def _validate_name(name):
        if not NAME_PATTERN.match(name or ""):
            raise FSError(
                "Invalid file name. Use letters, digits, '.', '_' or '-' "
                "(start with a letter or digit, max 128 characters)."
            )

    @staticmethod
    def _level(identifier):
        return read_json(PERMISSIONS_FILE, {}).get(identifier, "private")

    def _resolve(self, user, name):
        metadata = read_json(METADATA_FILE, {})
        own = file_identifier(user, name)
        if own in metadata:
            return own, metadata[own]
        for identifier in sorted(metadata):
            if metadata[identifier]["name"] == name:
                return identifier, metadata[identifier]
        raise FSError("File not found.")

    def _check(self, user, owner, identifier, level, operation):
        allowed = can_access(user, owner, level, operation)
        log_permission_check(user, operation, identifier, level, allowed)
        if not allowed:
            raise FSError("Permission denied.")

    @contextlib.contextmanager
    def _queued(self, user, operation, target):
        """Record an operation in the temp/ operation queue and log its result."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        path = os.path.join(TEMP_DIR, f"op_{os.getpid()}_{time.time_ns()}.json")
        record = {
            "client_id": os.getpid(),
            "request_timestamp": time.time(),
            "user": user,
            "operation": operation,
            "target": target,
            "status": "pending",
        }
        write_json(path, record)
        try:
            yield record
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = str(exc)
            write_json(path, record)
            log_operation(user, operation, target, "FAILED", str(exc))
            raise
        record["status"] = "done"
        write_json(path, record)
        log_operation(user, operation, target, "SUCCESS")

    @contextlib.contextmanager
    def _exclusive(self, identifier, file_name):
        """Exclusive write lock for a file; fails immediately if busy."""
        lock = FileLock(os.path.join(TEMP_DIR, f"{identifier}.lock"), self.timeout)
        if not lock.acquire(wait=0):
            raise FSError(
                f"File '{file_name}' is being written by another process. Please retry later."
            )
        try:
            yield
        finally:
            lock.release()

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        users = read_json(USERS_FILE, {})
        record = users.get(username)
        if record is None:
            log_operation(username, "LOGIN_FAILED", None, "FAILED", "unknown user")
            raise FSError("Login failed: unknown user.")
        if record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", None, "FAILED", "incorrect password")
            raise FSError("Login failed: incorrect password.")

        def register(data):
            sessions = data.setdefault("sessions", {})
            for sid in list(sessions):
                if not _pid_alive(sessions[sid].get("pid")):
                    del sessions[sid]
            if len(sessions) >= self.max_clients:
                return None
            sid = uuid.uuid4().hex
            sessions[sid] = {
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.time(),
            }
            return sid

        session_id = self._update_sessions(register)
        if session_id is None:
            log_operation(username, "LOGIN_FAILED", None, "FAILED", "maximum clients reached")
            raise FSError("Maximum number of clients reached.")
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username = self._user_for_session(session_id)

        def remove(data):
            data.setdefault("sessions", {}).pop(session_id, None)
            return None

        self._update_sessions(remove)
        log_operation(username, "LOGOUT", None, "SUCCESS", f"session={session_id}")
        return username

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        user = self._user_for_session(session_id)
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        identifier = file_identifier(user, file_name)
        data = b""
        digest = sha256_hex(data)

        with self._queued(user, "CREATE_FILE", identifier):
            with self._exclusive(identifier, file_name):
                def reserve(meta):
                    if identifier in meta:
                        return False
                    meta[identifier] = {
                        "name": file_name,
                        "owner": user,
                        "created": time.time(),
                        "modified": time.time(),
                        "size": 0,
                        "sha256": digest,
                        "replicas": [],
                    }
                    return True

                if not self._update_metadata(reserve):
                    raise FSError("File already exists.")
                try:
                    replicas = self.storage.write_replicas(user, identifier, data)
                except FSError:
                    self._update_metadata(lambda m: _remove_entry(m, identifier))
                    raise
                self._update_metadata(
                    lambda m: _set_fields(m, identifier, replicas=replicas)
                )
                self._update_permissions(
                    lambda p: _set_permission(p, identifier, permission)
                )
        return identifier

    def read_file(self, session_id, file_name):
        user = self._user_for_session(session_id)
        self._validate_name(file_name)
        identifier, meta = self._resolve(user, file_name)
        level = self._level(identifier)

        with self._queued(user, "READ_FILE", identifier):
            self._check(user, meta["owner"], identifier, level, "read")
            content, repaired = self.storage.read(
                meta["owner"], identifier, meta.get("sha256")
            )
            if repaired:
                live = self.storage.live_replicas(meta["owner"], identifier, meta.get("sha256"))
                self._update_metadata(
                    lambda m: _set_fields(m, identifier, replicas=live)
                )
                log_operation(
                    user, "RECOVER_REPLICA", identifier, "SUCCESS",
                    f"servers={','.join(repaired)}",
                )
        return content

    def write_file(self, session_id, file_name, content):
        user = self._user_for_session(session_id)
        self._validate_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        identifier, meta = self._resolve(user, file_name)
        level = self._level(identifier)

        with self._queued(user, "WRITE_FILE", identifier):
            self._check(user, meta["owner"], identifier, level, "write")
            with self._exclusive(identifier, file_name):
                digest = sha256_hex(data)
                replicas = self.storage.write_replicas(meta["owner"], identifier, data)
                self._update_metadata(
                    lambda m: _set_fields(
                        m,
                        identifier,
                        size=len(data),
                        sha256=digest,
                        replicas=replicas,
                        modified=time.time(),
                    )
                )

    def delete_file(self, session_id, file_name):
        user = self._user_for_session(session_id)
        self._validate_name(file_name)
        identifier, meta = self._resolve(user, file_name)
        level = self._level(identifier)

        with self._queued(user, "DELETE_FILE", identifier):
            self._check(user, meta["owner"], identifier, level, "delete")
            with self._exclusive(identifier, file_name):
                self.storage.remove_replicas(meta["owner"], identifier)
                self._update_metadata(lambda m: _remove_entry(m, identifier))
                self._update_permissions(lambda p: _remove_permission(p, identifier))
        return identifier

    def search(self, session_id, keyword):
        user = self._user_for_session(session_id)
        needle = (keyword or "").lower()
        metadata = read_json(METADATA_FILE, {})
        permissions = read_json(PERMISSIONS_FILE, {})
        found = {}
        for server in self.storage.server_names:
            base = server_dir(server)
            if not os.path.isdir(base):
                continue
            for owner in os.listdir(base):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for entry in os.listdir(owner_dir):
                    meta = metadata.get(entry)
                    if meta is None or needle not in meta["name"].lower():
                        continue
                    level = permissions.get(entry, "private")
                    if not can_access(user, meta["owner"], level, "read"):
                        continue
                    record = found.setdefault(
                        entry,
                        {
                            "identifier": entry,
                            "name": meta["name"],
                            "owner": meta["owner"],
                            "locations": [],
                        },
                    )
                    record["locations"].append(server)
        results = [found[key] for key in sorted(found)]
        for item in results:
            item["locations"].sort()
        return results

    def list_files(self, session_id, owner=None):
        user = self._user_for_session(session_id)
        owner = owner or user
        metadata = read_json(METADATA_FILE, {})
        permissions = read_json(PERMISSIONS_FILE, {})
        results = []
        for identifier in sorted(metadata):
            meta = metadata[identifier]
            if meta["owner"] != owner:
                continue
            level = permissions.get(identifier, "private")
            if not can_access(user, meta["owner"], level, "read"):
                continue
            replicas = {
                server: self.storage.replica_state(
                    server, meta["owner"], identifier, meta.get("sha256")
                )[0]
                for server in self.storage.server_names
            }
            results.append(
                {
                    "identifier": identifier,
                    "name": meta["name"],
                    "owner": meta["owner"],
                    "permission": level,
                    "size": meta.get("size", 0),
                    "replicas": replicas,
                }
            )
        return results

    # ------------------------------------------------------------------
    # System operations
    # ------------------------------------------------------------------
    def integrity_check(self):
        metadata = read_json(METADATA_FILE, {})
        results = []
        for identifier in sorted(metadata):
            meta = metadata[identifier]
            base = {"identifier": identifier, "owner": meta["owner"], "name": meta["name"]}
            try:
                with self._exclusive(identifier, meta["name"]):
                    statuses, good, repaired = self.storage.check_and_repair(
                        meta["owner"], identifier, meta.get("sha256")
                    )
            except FSError as exc:
                base["error"] = str(exc)
                results.append(base)
                continue
            consistent = good is not None and all(
                state in ("ok", "repaired") for state in statuses.values()
            )
            if repaired:
                live = [s for s, st in statuses.items() if st in ("ok", "repaired")]
                self._update_metadata(
                    lambda m, i=identifier, lv=live: _set_fields(m, i, replicas=lv)
                )
            log_operation(
                None,
                "INTEGRITY_CHECK",
                identifier,
                "CONSISTENT" if consistent else "INCONSISTENT",
                ",".join(f"{s}={st}" for s, st in statuses.items()),
            )
            base.update(
                {
                    "replicas": statuses,
                    "consistent": consistent,
                    "repaired": repaired,
                }
            )
            results.append(base)
        return results

    def status(self):
        sessions = self._active_sessions()
        metadata = read_json(METADATA_FILE, {})
        files = []
        for identifier in sorted(metadata):
            meta = metadata[identifier]
            replicas = {
                server: self.storage.replica_state(
                    server, meta["owner"], identifier, meta.get("sha256")
                )[0]
                for server in self.storage.server_names
            }
            files.append({"identifier": identifier, "owner": meta["owner"], "replicas": replicas})
        return {
            "active_clients": [
                {"session_id": sid, "username": info["username"], "pid": info["pid"]}
                for sid, info in sorted(sessions.items())
            ],
            "max_clients": self.max_clients,
            "servers": self.storage.health_report(),
            "files": files,
        }

    def config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_directories(self.system_config["servers"])
        ensure_config_files()

    def cleanup_system(self):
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
        write_json(PERMISSIONS_FILE, {})
        ensure_directories(self.system_config["servers"])
