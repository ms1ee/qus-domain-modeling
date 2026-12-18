"""Proxy server: authentication, sessions, permissions, replication and file operations."""

import copy
import hashlib
import os
import shutil
import time
import uuid

from distributed_fs.common import (
    BUSY_MESSAGE,
    CLIENTS_DIR,
    DEFAULT_SYSTEM_CONFIG,
    DEFAULT_USERS,
    INDEX_FILE,
    LOGS_DIR,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    TEMP_DIR,
    USERS_FILE,
    FileLock,
    OperationError,
    append_log,
    ensure_directories,
    ensure_json,
    now_iso,
    read_json,
    safe_name,
    validate_file_name,
    write_json,
)

STATE_BUSY_MESSAGE = "System is busy, please retry later."

OPERATION_CODES = {"read": "READ_FILE", "write": "WRITE_FILE", "delete": "DELETE_FILE"}
OPERATION_ALLOWED = {
    "read": ("full", "writable", "readonly"),
    "write": ("full", "writable"),
    "delete": ("full",),
}
READABLE_LEVELS = OPERATION_ALLOWED["read"]


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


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
    """Proxy server that mediates all client requests to the storage servers."""

    def __init__(self):
        ensure_directories()
        ensure_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
        ensure_json(USERS_FILE, DEFAULT_USERS)
        ensure_json(PERMISSIONS_FILE, {})
        self.system_config = self._load_system_config()

    # ------------------------------------------------------------------
    # Configuration and small helpers
    # ------------------------------------------------------------------
    def _load_system_config(self):
        config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
        loaded = read_json(SYSTEM_CONFIG_FILE, {})
        if isinstance(loaded, dict):
            config.update(loaded)
        config["storage_servers"] = list(config["storage_servers"])
        for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size", "replica_count"):
            config[key] = int(config[key])
        config["storage_server_count"] = len(config["storage_servers"])
        return config

    @property
    def servers(self):
        return list(self.system_config["storage_servers"])

    @property
    def operation_timeout(self):
        return self.system_config["operation_timeout"]

    @property
    def max_file_size(self):
        return self.system_config["max_file_size"]

    def _load_users(self):
        users = read_json(USERS_FILE, DEFAULT_USERS)
        return users if isinstance(users, dict) else copy.deepcopy(DEFAULT_USERS)

    def _load_permissions(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_permissions(self, permissions):
        write_json(PERMISSIONS_FILE, permissions)

    def _load_index(self):
        data = read_json(INDEX_FILE, {"files": {}})
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            data = {"files": {}}
        return data

    def _save_index(self, index):
        write_json(INDEX_FILE, index)

    def _load_sessions(self):
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        return sessions if isinstance(sessions, dict) else {}

    def _save_sessions(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    @staticmethod
    def _is_active(session):
        return session.get("login_status") == "online" and _pid_alive(session.get("pid"))

    def _state_lock(self):
        return FileLock("state", timeout=self.operation_timeout, wait=5.0,
                        busy_message=STATE_BUSY_MESSAGE)

    def _file_lock(self, file_id):
        return FileLock(f"file_{file_id}", timeout=self.operation_timeout, wait=0.0,
                        busy_message=BUSY_MESSAGE)

    def _authenticate(self, session_id):
        sessions = self._load_sessions()
        session = sessions.get(session_id) if session_id else None
        if not isinstance(session, dict) or session.get("login_status") != "online":
            raise OperationError("Please login first.")
        return session

    # ------------------------------------------------------------------
    # Operation queue (temp/ files kept after completion)
    # ------------------------------------------------------------------
    def _enqueue(self, session, operation, target):
        timestamp = time.time()
        file_name = (f"queue_{int(timestamp * 1000)}_{safe_name(session['client_id'])}_"
                     f"{operation}_{uuid.uuid4().hex[:8]}.json")
        path = os.path.join(TEMP_DIR, file_name)
        write_json(path, {
            "queue_file": file_name,
            "client_id": session["client_id"],
            "username": session["username"],
            "request_timestamp": now_iso(),
            "operation_type": operation,
            "target_file": target,
            "status": "PENDING",
        })
        return path

    def _update_queue(self, path, status):
        data = read_json(path, {})
        if isinstance(data, dict):
            data["status"] = status
            data["completed_at"] = now_iso()
            write_json(path, data)

    def _run_queued(self, session, operation, target, action):
        path = self._enqueue(session, operation, target)
        try:
            result = action()
        except Exception:
            self._update_queue(path, "FAILED")
            raise
        self._update_queue(path, "DONE")
        return result

    # ------------------------------------------------------------------
    # Storage server helpers
    # ------------------------------------------------------------------
    def _replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def _server_healthy(self, server):
        path = os.path.join(SERVERS_DIR, server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def _replica_status(self, server, owner, file_id, checksum):
        if not self._server_healthy(server):
            return "UNAVAILABLE"
        path = self._replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return "MISSING"
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return "MISSING"
        return "OK" if _sha256(data) == checksum else "CORRUPTED"

    def _write_bytes(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def _write_replicas(self, owner, file_id, data):
        written = []
        for server in self.servers:
            if not self._server_healthy(server):
                continue
            try:
                self._write_bytes(self._replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        return written

    def _read_good_copy(self, owner, file_id, checksum):
        for server in self.servers:
            if not self._server_healthy(server):
                continue
            path = self._replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                continue
            if _sha256(data) == checksum:
                return data
        return None

    def _repair(self, owner, file_id, checksum, data):
        """Restore missing or corrupted replicas from a verified copy."""
        recovered = []
        for server in self.servers:
            if self._replica_status(server, owner, file_id, checksum) == "OK":
                continue
            if not self._server_healthy(server):
                continue
            try:
                self._write_bytes(self._replica_path(server, owner, file_id), data)
                recovered.append(server)
            except OSError:
                continue
        return recovered

    def _fetch(self, file_id, meta):
        owner = meta["owner"]
        checksum = meta["checksum"]
        data = self._read_good_copy(owner, file_id, checksum)
        if data is None:
            raise OperationError("File data is unavailable on all storage servers.")
        recovered = self._repair(owner, file_id, checksum, data)
        if recovered:
            append_log("system", "RECOVER_REPLICA", file_id, result="RECOVERED:" + ",".join(recovered))
        return data

    def _healthy_locations(self, owner, file_id, checksum):
        return [s for s in self.servers
                if self._replica_status(s, owner, file_id, checksum) == "OK"]

    def _distribution(self, owner, file_id, checksum):
        return {s: self._replica_status(s, owner, file_id, checksum) for s in self.servers}

    # ------------------------------------------------------------------
    # Name resolution and permissions
    # ------------------------------------------------------------------
    def _resolve(self, index, username, file_name):
        files = index["files"]
        own_id = f"{username}_{file_name}"
        if own_id in files:
            return own_id
        matches = sorted(fid for fid, meta in files.items() if meta.get("file_name") == file_name)
        return matches[0] if matches else None

    def _check_permission(self, username, file_id, owner, level, operation):
        if username == owner:
            granted = True
            verification = "GRANTED (owner)"
        else:
            granted = level in OPERATION_ALLOWED[operation]
            verification = "GRANTED" if granted else "DENIED"
        append_log(username, "PERMISSION_CHECK", file_id, level, verification,
                   OPERATION_CODES[operation])
        if not granted:
            append_log(username, OPERATION_CODES[operation], file_id, level, verification, "DENIED")
            raise OperationError("Permission denied.")

    def _find_file(self, session, file_name):
        index = self._load_index()
        file_id = self._resolve(index, session["username"], file_name)
        if file_id is None:
            raise OperationError("File not found.")
        return index, file_id

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        """Return (session_id or None, message)."""
        users = self._load_users()
        account = users.get(username)
        if not isinstance(account, dict) or account.get("password") != password:
            append_log(username, "LOGIN_FAILED", result="FAILED")
            return None, "Invalid username or password."
        try:
            with self._state_lock():
                sessions = {sid: s for sid, s in self._load_sessions().items() if self._is_active(s)}
                if len(sessions) >= self.system_config["max_clients"]:
                    self._save_sessions(sessions)
                    append_log(username, "LOGIN_FAILED", result="MAX_CLIENTS_REACHED")
                    return None, "Maximum number of clients reached."
                session_id = uuid.uuid4().hex
                sessions[session_id] = {
                    "client_id": client_id,
                    "username": username,
                    "login_status": "online",
                    "login_time": now_iso(),
                    "pid": os.getpid(),
                }
                self._save_sessions(sessions)
        except OperationError as exc:
            return None, str(exc)
        append_log(username, "LOGIN_SUCCESS", result="SUCCESS")
        return session_id, f"Login successful. Welcome, {username}."

    def logout(self, session_id):
        session = self._authenticate(session_id)
        with self._state_lock():
            sessions = self._load_sessions()
            sessions.pop(session_id, None)
            self._save_sessions(sessions)
        append_log(session["username"], "LOGOUT", result="SUCCESS")
        return "Logged out successfully."

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._authenticate(session_id)
        user = session["username"]
        validate_file_name(file_name)
        permission = (permission or "").lower()
        if permission not in PERMISSION_LEVELS:
            raise OperationError("Invalid permission level. Use one of: full, writable, readonly, private.")
        file_id = f"{user}_{file_name}"

        def action():
            with self._file_lock(file_id):
                with self._state_lock():
                    index = self._load_index()
                    if file_id in index["files"]:
                        raise OperationError("File already exists.")
                    data = b""
                    written = self._write_replicas(user, file_id, data)
                    if not written:
                        raise OperationError("No storage server is available.")
                    index["files"][file_id] = {
                        "file_name": file_name,
                        "owner": user,
                        "created_at": now_iso(),
                        "size": len(data),
                        "checksum": _sha256(data),
                        "last_synced_at": now_iso(),
                    }
                    self._save_index(index)
                    permissions = self._load_permissions()
                    permissions[file_id] = permission
                    self._save_permissions(permissions)
            append_log(user, "CREATE_FILE", file_id, permission, "GRANTED", "SUCCESS")
            return "File created successfully."

        return self._run_queued(session, "CREATE_FILE", file_id, action)

    def read_file(self, session_id, file_name):
        session = self._authenticate(session_id)
        user = session["username"]
        index, file_id = self._find_file(session, file_name)
        meta = index["files"][file_id]
        level = self._load_permissions().get(file_id, "private")

        def action():
            self._check_permission(user, file_id, meta["owner"], level, "read")
            data = self._fetch(file_id, meta)
            append_log(user, "READ_FILE", file_id, level, "GRANTED", "SUCCESS")
            return data.decode("utf-8", errors="replace")

        return self._run_queued(session, "READ_FILE", file_id, action)

    def write_file(self, session_id, file_name, content):
        session = self._authenticate(session_id)
        user = session["username"]
        data = str(content).encode("utf-8")
        if len(data) > self.max_file_size:
            raise OperationError("File exceeds the 500KB size limit.")
        index, file_id = self._find_file(session, file_name)
        owner = index["files"][file_id]["owner"]
        level = self._load_permissions().get(file_id, "private")

        def action():
            self._check_permission(user, file_id, owner, level, "write")
            with self._file_lock(file_id):
                with self._state_lock():
                    fresh = self._load_index()
                    meta = fresh["files"].get(file_id)
                    if meta is None:
                        raise OperationError("File not found.")
                    written = self._write_replicas(owner, file_id, data)
                    if not written:
                        raise OperationError("No storage server is available.")
                    meta.update(size=len(data), checksum=_sha256(data), last_synced_at=now_iso())
                    self._save_index(fresh)
            append_log(user, "WRITE_FILE", file_id, level, "GRANTED", "SUCCESS")
            return "File written successfully."

        return self._run_queued(session, "WRITE_FILE", file_id, action)

    def delete_file(self, session_id, file_name):
        session = self._authenticate(session_id)
        user = session["username"]
        index, file_id = self._find_file(session, file_name)
        owner = index["files"][file_id]["owner"]
        level = self._load_permissions().get(file_id, "private")

        def action():
            self._check_permission(user, file_id, owner, level, "delete")
            with self._file_lock(file_id):
                with self._state_lock():
                    fresh = self._load_index()
                    if fresh["files"].pop(file_id, None) is None:
                        raise OperationError("File not found.")
                    for server in self.servers:
                        path = self._replica_path(server, owner, file_id)
                        if os.path.isfile(path):
                            try:
                                os.remove(path)
                            except OSError:
                                pass
                    self._save_index(fresh)
                    permissions = self._load_permissions()
                    permissions.pop(file_id, None)
                    self._save_permissions(permissions)
            append_log(user, "DELETE_FILE", file_id, level, "GRANTED", "SUCCESS")
            return "File deleted successfully."

        return self._run_queued(session, "DELETE_FILE", file_id, action)

    def describe_file(self, session_id, file_name):
        """Return metadata for a file the caller is allowed to read."""
        session = self._authenticate(session_id)
        user = session["username"]
        index, file_id = self._find_file(session, file_name)
        meta = index["files"][file_id]
        level = self._load_permissions().get(file_id, "private")
        self._check_permission(user, file_id, meta["owner"], level, "read")
        return {
            "file_id": file_id,
            "file_name": meta["file_name"],
            "owner": meta["owner"],
            "permission": level,
            "size": meta["size"],
            "created_at": meta["created_at"],
            "distribution": self._distribution(meta["owner"], file_id, meta["checksum"]),
        }

    def search(self, session_id, keyword):
        session = self._authenticate(session_id)
        user = session["username"]
        index = self._load_index()
        permissions = self._load_permissions()
        needle = str(keyword).lower()
        results = []
        for file_id, meta in sorted(index["files"].items()):
            if needle not in meta["file_name"].lower():
                continue
            level = permissions.get(file_id, "private")
            accessible = meta["owner"] == user or level in READABLE_LEVELS
            results.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": level,
                "accessible": accessible,
                "locations": self._healthy_locations(meta["owner"], file_id, meta["checksum"]),
            })
        append_log(user, "SEARCH_FILES", keyword, result=f"{len(results)} matches")
        return results

    def list_files(self, session_id, owner=None):
        session = self._authenticate(session_id)
        user = session["username"]
        owner = owner or user
        if owner not in self._load_users():
            raise OperationError("User not found.")
        index = self._load_index()
        permissions = self._load_permissions()
        rows = []
        for file_id, meta in sorted(index["files"].items()):
            if meta["owner"] != owner:
                continue
            level = permissions.get(file_id, "private")
            rows.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": owner,
                "permission": level,
                "size": meta["size"],
                "accessible": user == owner or level in READABLE_LEVELS,
                "distribution": self._distribution(owner, file_id, meta["checksum"]),
            })
        append_log(user, "LIST_FILES", owner, result=f"{len(rows)} files")
        return rows

    def integrity_check(self, session_id):
        session = self._authenticate(session_id)
        user = session["username"]
        index = self._load_index()
        results = []
        for file_id, meta in sorted(index["files"].items()):
            owner = meta["owner"]
            checksum = meta["checksum"]
            statuses = self._distribution(owner, file_id, checksum)
            recovered = []
            good = [s for s, st in statuses.items() if st == "OK"]
            if good and len(good) < len(self.servers):
                data = self._read_good_copy(owner, file_id, checksum)
                if data is not None:
                    recovered = self._repair(owner, file_id, checksum, data)
                    if recovered:
                        append_log("system", "RECOVER_REPLICA", file_id,
                                   result="RECOVERED:" + ",".join(recovered))
                        statuses = self._distribution(owner, file_id, checksum)
                        good = [s for s, st in statuses.items() if st == "OK"]
            if not good:
                consistency = "LOST"
            elif len(good) == len(self.servers):
                consistency = "CONSISTENT"
            else:
                consistency = "DEGRADED"
            results.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": owner,
                "existence": "EXISTS" if good else "MISSING",
                "statuses": statuses,
                "recovered": recovered,
                "consistency": consistency,
            })
        append_log(user, "INTEGRITY_CHECK", "-", result=f"{len(results)} files checked")
        return results

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def status(self):
        sessions = self._load_sessions()
        active = [{
            "client_id": s.get("client_id"),
            "username": s.get("username"),
            "pid": s.get("pid"),
            "login_time": s.get("login_time"),
        } for s in sessions.values() if self._is_active(s)]

        index = self._load_index()
        servers_info = []
        for server in self.servers:
            healthy = self._server_healthy(server)
            count = 0
            for file_id, meta in index["files"].items():
                if os.path.isfile(self._replica_path(server, meta["owner"], file_id)):
                    count += 1
            servers_info.append({
                "server": server,
                "status": "HEALTHY" if healthy else "UNAVAILABLE",
                "replicas": count,
            })

        files = []
        for file_id, meta in sorted(index["files"].items()):
            locations = self._healthy_locations(meta["owner"], file_id, meta["checksum"])
            files.append({
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "locations": locations,
            })

        return {
            "active_clients": active,
            "max_clients": self.system_config["max_clients"],
            "storage_servers": servers_info,
            "file_count": len(index["files"]),
            "files": files,
        }

    def config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_directories()
        ensure_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
        ensure_json(USERS_FILE, DEFAULT_USERS)
        ensure_json(PERMISSIONS_FILE, {})
        return "System initialized."

    def cleanup(self):
        with self._state_lock():
            for folder in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
                if not os.path.isdir(folder):
                    continue
                for entry in os.listdir(folder):
                    path = os.path.join(folder, entry)
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        try:
                            os.remove(path)
                        except OSError:
                            pass
            ensure_directories()
        append_log("system", "CLEANUP", result="SUCCESS")
        return "System cleaned up."
