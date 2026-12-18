"""Proxy server: authentication, sessions, permissions, replication and file operations.

All shared state (sessions, metadata, permissions, locks, operation queue) is kept
in files, so several client processes can each hold their own Proxy instance.
"""

import os
import shutil
import time
import uuid
from datetime import datetime

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    METADATA_FILE,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
    TEMP_DIR,
    USERS_FILE,
    FSError,
    ensure_layout,
    load_system_config,
    now_str,
    read_json,
    sha256_bytes,
    validate_file_name,
    write_json_atomic,
)
from distributed_fs.locks import FileLock
from distributed_fs.oplog import log_operation

PERMISSION_ERROR = "Permission denied."
BUSY_MESSAGE = "File is being written by another process, please retry later."
SYSTEM_BUSY = "System is busy, please retry later."


def _pid_alive(pid):
    if pid <= 0 or pid == os.getpid():
        return pid == os.getpid()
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


def _is_allowed(username, owner, level, action):
    """Permission matrix.

    owner: always allowed.
    full: everyone may read, write and delete.
    writable: everyone may read and write (no deletion).
    readonly: everyone may read only.
    private: only the owner.
    """
    if username == owner or level == "full":
        return True
    if level == "writable":
        return action in ("read", "write")
    if level == "readonly":
        return action == "read"
    return False


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _lock(self, resource, wait=None):
        """Acquire a named lock. Returns the FileLock, or None if busy."""
        if wait is None:
            wait = self.system_config["operation_timeout"]
        lock = FileLock(resource, owner=f"pid_{os.getpid()}",
                        timeout=self.system_config["operation_timeout"])
        return lock if lock.acquire(wait=wait) else None

    def _enqueue(self, client_id, operation, target):
        """Record an operation in the temp/ operation queue (kept after completion)."""
        name = f"queue_{time.time_ns()}_{client_id}_{uuid.uuid4().hex[:8]}.json"
        entry = {
            "client_id": client_id,
            "request_timestamp": datetime.now().isoformat(timespec="milliseconds"),
            "operation_type": operation,
            "target": target,
        }
        write_json_atomic(os.path.join(TEMP_DIR, name), entry)

    def _load_sessions(self):
        data = read_json(SESSIONS_FILE, {})
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
            data = {"sessions": {}}
        return data

    def _get_session(self, session_id):
        sessions = self._load_sessions()["sessions"]
        info = sessions.get(session_id) if session_id else None
        if not info or info.get("login_status") != "online":
            raise FSError("Not logged in. Use: login <username> <password>")
        return info

    def _load_meta(self):
        meta = read_json(METADATA_FILE, {})
        return meta if isinstance(meta, dict) else {}

    def _save_meta(self, meta):
        write_json_atomic(METADATA_FILE, meta)

    def _load_perms(self):
        perms = read_json(PERMISSIONS_FILE, {})
        return perms if isinstance(perms, dict) else {}

    def _fail(self, session, operation, target, message):
        log_operation(session["username"], session["client_id"], operation,
                      target, "FAILED", message)
        raise FSError(message)

    def _replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def _server_healthy(self, server):
        path = os.path.join(SERVERS_DIR, server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def _healthy_servers(self):
        return [s for s in self.system_config["storage_servers"] if self._server_healthy(s)]

    def _write_replica(self, server, owner, file_id, data):
        path = self._replica_path(server, owner, file_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)

    def _inspect(self, file_id, info):
        """Check every replica against the recorded hash.

        Returns (good_content_bytes_or_None, {server: status}) where status is one of
        ok, missing, stale, unavailable.
        """
        expected = info.get("sha256")
        statuses = {}
        good = None
        for server in info.get("replicas", []):
            if not self._server_healthy(server):
                statuses[server] = "unavailable"
                continue
            path = self._replica_path(server, info["owner"], file_id)
            if not os.path.isfile(path):
                statuses[server] = "missing"
                continue
            with open(path, "rb") as f:
                data = f.read()
            if sha256_bytes(data) == expected:
                statuses[server] = "ok"
                if good is None:
                    good = data
            else:
                statuses[server] = "stale"
        return good, statuses

    def _repair(self, file_id, user, client_id):
        """Recover missing/stale replicas from a healthy copy.

        Returns (repaired_servers, statuses). statuses is None when the file is busy.
        """
        lock = self._lock(f"file_{file_id}", wait=0)
        if lock is None:
            return [], None
        try:
            info = self._load_meta().get(file_id)
            if info is None:
                return [], None
            good, statuses = self._inspect(file_id, info)
            if good is None:
                return [], statuses
            repaired = []
            for server, state in statuses.items():
                if state in ("missing", "stale") and self._server_healthy(server):
                    self._write_replica(server, info["owner"], file_id, good)
                    statuses[server] = "recovered"
                    repaired.append(server)
                    log_operation(user, client_id, "RECOVER_REPLICA", file_id,
                                  "SUCCESS", f"server={server}")
            return repaired, statuses
        finally:
            lock.release()

    def _resolve(self, session, file_name, operation):
        """Find the file: the current user's file first, else another user's file."""
        meta = self._load_meta()
        own_id = f"{session['username']}_{file_name}"
        if own_id in meta:
            return own_id, meta
        for fid in sorted(meta):
            if meta[fid].get("name") == file_name:
                return fid, meta
        self._fail(session, operation, file_name, "File not found.")

    def _check_permission(self, session, file_id, info, action):
        perms = self._load_perms()
        level = perms.get(file_id, "private")
        allowed = _is_allowed(session["username"], info["owner"], level, action)
        log_operation(session["username"], session["client_id"], "PERMISSION_CHECK",
                      file_id, "GRANTED" if allowed else "DENIED",
                      f"operation={action} permission={level}")
        if not allowed:
            self._fail(session, f"{action.upper()}_FILE", file_id, PERMISSION_ERROR)

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        client_id = f"client_{os.getpid()}"
        users = read_json(USERS_FILE, {})
        if not isinstance(users, dict) or username not in users or users[username] != password:
            log_operation(username, client_id, "LOGIN_FAILED", None, "FAILED",
                          "invalid credentials")
            raise FSError("Login failed: invalid username or password.")

        lock = self._lock("sessions")
        if lock is None:
            raise FSError(SYSTEM_BUSY)
        try:
            data = self._load_sessions()
            sessions = data["sessions"]
            for sid in list(sessions):
                if not _pid_alive(int(sessions[sid].get("pid", 0))):
                    del sessions[sid]
            online = sum(1 for s in sessions.values() if s.get("login_status") == "online")
            if online >= int(self.system_config["max_clients"]):
                log_operation(username, client_id, "LOGIN_FAILED", None, "FAILED",
                              "Maximum number of clients reached.")
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": now_str(),
                "pid": os.getpid(),
            }
            write_json_atomic(SESSIONS_FILE, data)
        finally:
            lock.release()

        log_operation(username, client_id, "LOGIN_SUCCESS", None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._get_session(session_id)
        lock = self._lock("sessions")
        if lock is None:
            raise FSError(SYSTEM_BUSY)
        try:
            data = self._load_sessions()
            data["sessions"].pop(session_id, None)
            write_json_atomic(SESSIONS_FILE, data)
        finally:
            lock.release()
        log_operation(session["username"], session["client_id"], "LOGOUT", None, "SUCCESS")
        return "Logged out successfully."

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._get_session(session_id)
        validate_file_name(file_name)
        level = (permission or "").lower()
        if level not in PERMISSION_LEVELS:
            self._fail(session, "CREATE_FILE", file_name,
                       "Invalid permission. Use one of: full, writable, readonly, private.")
        storage = list(self.system_config["storage_servers"])
        healthy = self._healthy_servers()
        if not healthy:
            self._fail(session, "CREATE_FILE", file_name, "No storage server is available.")

        user = session["username"]
        file_id = f"{user}_{file_name}"
        lock = self._lock("metadata")
        if lock is None:
            raise FSError(SYSTEM_BUSY)
        try:
            meta = self._load_meta()
            if file_id in meta:
                self._fail(session, "CREATE_FILE", file_id, "File already exists.")
            for server in storage:
                if server in healthy:
                    self._write_replica(server, user, file_id, b"")
            stamp = now_str()
            meta[file_id] = {
                "name": file_name,
                "owner": user,
                "created": stamp,
                "modified": stamp,
                "size": 0,
                "sha256": sha256_bytes(b""),
                "replicas": storage,
            }
            perms = self._load_perms()
            perms[file_id] = level
            self._save_meta(meta)
            write_json_atomic(PERMISSIONS_FILE, perms)
        finally:
            lock.release()

        log_operation(user, session["client_id"], "CREATE_FILE", file_id, "SUCCESS",
                      f"permission={level}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._get_session(session_id)
        validate_file_name(file_name)
        file_id, meta = self._resolve(session, file_name, "READ_FILE")
        info = meta[file_id]
        self._check_permission(session, file_id, info, "read")

        good, statuses = self._inspect(file_id, info)
        if good is None:
            lock = self._lock(f"file_{file_id}", wait=0)
            if lock is None:
                self._fail(session, "READ_FILE", file_id, BUSY_MESSAGE)
            lock.release()
            self._fail(session, "READ_FILE", file_id,
                       "File unavailable: no valid replica found.")

        if any(state != "ok" for state in statuses.values()):
            self._repair(file_id, session["username"], session["client_id"])

        log_operation(session["username"], session["client_id"], "READ_FILE", file_id,
                      "SUCCESS", "source=storage")
        return good.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._get_session(session_id)
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > int(self.system_config["max_file_size"]):
            self._fail(session, "WRITE_FILE", file_name, "File exceeds the 500KB size limit.")

        file_id, meta = self._resolve(session, file_name, "WRITE_FILE")
        info = meta[file_id]
        self._check_permission(session, file_id, info, "write")

        healthy = self._healthy_servers()
        if not healthy:
            self._fail(session, "WRITE_FILE", file_id, "No storage server is available.")

        lock = self._lock(f"file_{file_id}", wait=0)
        if lock is None:
            self._fail(session, "WRITE_FILE", file_id, BUSY_MESSAGE)
        try:
            self._enqueue(session["client_id"], "WRITE_FILE", file_id)
            for server in info["replicas"]:
                if server in healthy:
                    self._write_replica(server, info["owner"], file_id, data)
            meta_lock = self._lock("metadata")
            if meta_lock is None:
                self._fail(session, "WRITE_FILE", file_id, SYSTEM_BUSY)
            try:
                meta = self._load_meta()
                if file_id in meta:
                    meta[file_id].update(size=len(data), sha256=sha256_bytes(data),
                                         modified=now_str())
                    self._save_meta(meta)
            finally:
                meta_lock.release()
        finally:
            lock.release()

        log_operation(session["username"], session["client_id"], "WRITE_FILE", file_id,
                      "SUCCESS", f"size={len(data)}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._get_session(session_id)
        validate_file_name(file_name)
        file_id, meta = self._resolve(session, file_name, "DELETE_FILE")
        info = meta[file_id]
        self._check_permission(session, file_id, info, "delete")

        lock = self._lock(f"file_{file_id}", wait=0)
        if lock is None:
            self._fail(session, "DELETE_FILE", file_id, BUSY_MESSAGE)
        try:
            self._enqueue(session["client_id"], "DELETE_FILE", file_id)
            for server in info["replicas"]:
                path = self._replica_path(server, info["owner"], file_id)
                if self._server_healthy(server) and os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
            meta_lock = self._lock("metadata")
            if meta_lock is None:
                self._fail(session, "DELETE_FILE", file_id, SYSTEM_BUSY)
            try:
                meta = self._load_meta()
                meta.pop(file_id, None)
                self._save_meta(meta)
                perms = self._load_perms()
                perms.pop(file_id, None)
                write_json_atomic(PERMISSIONS_FILE, perms)
            finally:
                meta_lock.release()
        finally:
            lock.release()

        log_operation(session["username"], session["client_id"], "DELETE_FILE", file_id,
                      "SUCCESS")
        return "File deleted successfully."

    def search(self, session_id, keyword):
        """Search all storage server locations for readable files whose name matches."""
        session = self._get_session(session_id)
        kw = (keyword or "").lower()
        meta = self._load_meta()
        perms = self._load_perms()

        locations = {}
        for server in self.system_config["storage_servers"]:
            if not self._server_healthy(server):
                continue
            base = os.path.join(SERVERS_DIR, server)
            try:
                owners = sorted(os.listdir(base))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for fname in os.listdir(owner_dir):
                    locations.setdefault(fname, []).append(server)

        results = []
        for fid in sorted(meta):
            info = meta[fid]
            if kw not in info.get("name", "").lower():
                continue
            level = perms.get(fid, "private")
            if not _is_allowed(session["username"], info["owner"], level, "read"):
                continue
            results.append({
                "file_id": fid,
                "name": info["name"],
                "owner": info["owner"],
                "permission": level,
                "locations": sorted(locations.get(fid, [])),
            })

        log_operation(session["username"], session["client_id"], "SEARCH_FILE", kw,
                      "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        """List a user's files with their distribution status across replicas."""
        session = self._get_session(session_id)
        target = owner or session["username"]
        meta = self._load_meta()
        perms = self._load_perms()

        rows = []
        for fid in sorted(meta):
            info = meta[fid]
            if info.get("owner") != target:
                continue
            level = perms.get(fid, "private")
            if not _is_allowed(session["username"], info["owner"], level, "read"):
                continue
            _, statuses = self._inspect(fid, info)
            rows.append({
                "file_id": fid,
                "name": info.get("name", fid),
                "owner": info["owner"],
                "permission": level,
                "size": info.get("size", 0),
                "replicas": statuses,
            })

        log_operation(session["username"], session["client_id"], "LIST_FILES", target,
                      "SUCCESS", f"files={len(rows)}")
        return rows

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def integrity_check(self):
        """Verify existence and content of every replica; recover where possible."""
        meta = self._load_meta()
        results = []
        for fid in sorted(meta):
            repaired, statuses = self._repair(fid, "system", "-")
            if statuses is None:
                outcome = "BUSY: file is being written, retry later"
            elif not any(s in ("ok", "recovered") for s in statuses.values()):
                outcome = "UNRECOVERABLE: no valid replica"
            elif repaired:
                outcome = "RECOVERED from a healthy replica"
            elif all(s == "ok" for s in statuses.values()):
                outcome = "CONSISTENT"
            else:
                outcome = "DEGRADED: some replicas unavailable"
            results.append({"file_id": fid, "replicas": statuses or {}, "outcome": outcome})

        log_operation("system", "-", "INTEGRITY_CHECK", None, "SUCCESS",
                      f"files={len(results)}")
        return results

    def status(self):
        sessions = self._load_sessions()["sessions"]
        clients = []
        for info in sessions.values():
            if info.get("login_status") == "online" and _pid_alive(int(info.get("pid", 0))):
                clients.append({
                    "client_id": info.get("client_id"),
                    "username": info.get("username"),
                    "login_time": info.get("login_time"),
                })

        meta = self._load_meta()
        servers = {}
        for server in self.system_config["storage_servers"]:
            healthy = self._server_healthy(server)
            servers[server] = {"health": "healthy" if healthy else "unavailable",
                               "replicas": 0}

        distribution = {}
        for fid in sorted(meta):
            info = meta[fid]
            holders = []
            for server in info.get("replicas", []):
                if (self._server_healthy(server)
                        and os.path.isfile(self._replica_path(server, info["owner"], fid))):
                    holders.append(server)
                    if server in servers:
                        servers[server]["replicas"] += 1
            distribution[fid] = holders

        return {
            "clients": clients,
            "max_clients": int(self.system_config["max_clients"]),
            "servers": servers,
            "total_files": len(meta),
            "distribution": distribution,
        }

    def show_config(self):
        cfg = dict(self.system_config)
        cfg["storage_server_count"] = len(self.system_config["storage_servers"])
        return cfg

    def init(self):
        ensure_layout()
        self.system_config = load_system_config()
        return "System initialized."

    def cleanup(self):
        """Delete all user data (servers/, clients/, logs/) but keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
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
        ensure_layout()
        self.system_config = load_system_config()
        return "System cleaned up."
