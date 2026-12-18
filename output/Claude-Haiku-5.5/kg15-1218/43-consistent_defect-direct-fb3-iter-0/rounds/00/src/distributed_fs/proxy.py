"""Proxy server: authentication, sessions, permissions, replication and file operations."""

import copy
import os
import shutil
import time
import uuid

from distributed_fs.common import (
    CLIENTS_DIR,
    DEFAULT_PERMISSIONS,
    DEFAULT_SYSTEM_CONFIG,
    DEFAULT_USERS,
    LOGS_DIR,
    PERMISSION_INPUT,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
    SYSTEM_FILE,
    TEMP_DIR,
    USERS_FILE,
    FSError,
    ensure_layout,
    load_json,
    log_event,
    now_str,
    save_json,
    sha256_hex,
    validate_file_name,
    write_bytes_atomic,
)
from distributed_fs.locking import ResourceLock, StateLock

QUEUE_MAX_ENTRIES = 50
RETRY_ATTEMPTS = 5
RETRY_DELAY = 0.1
BUSY_MESSAGE = "File is being written by another process. Please retry later."

# Operations allowed to a non-owner for each permission level.
# The owner always has full access.
ACCESS_RULES = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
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
    """Central proxy that mediates every client request to the storage servers."""

    def __init__(self):
        ensure_layout()
        self.system_config = self._load_system_config()

    # ------------------------------------------------------------------
    # Configuration and helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _load_system_config():
        cfg = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
        stored = load_json(SYSTEM_FILE, {})
        if isinstance(stored, dict):
            cfg.update(stored)
        return cfg

    def _servers(self):
        return list(self.system_config["storage_servers"])

    def _timeout(self):
        return float(self.system_config["operation_timeout"])

    def _server_healthy(self, server):
        path = os.path.join(SERVERS_DIR, server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def _replica_path(self, server, owner, fid):
        return os.path.join(SERVERS_DIR, server, owner, fid)

    def _load_meta(self):
        meta = load_json(PERMISSIONS_FILE, DEFAULT_PERMISSIONS)
        if not isinstance(meta, dict):
            meta = {}
        meta.setdefault("files", {})
        return meta

    def _save_meta(self, meta):
        save_json(PERMISSIONS_FILE, meta)

    @staticmethod
    def _active_sessions(sessions):
        return {
            sid: s
            for sid, s in sessions.items()
            if isinstance(s, dict) and s.get("status") == "online" and _pid_alive(s.get("pid"))
        }

    def _validate_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        sessions = self._active_sessions(load_json(SESSIONS_FILE, {}))
        session = sessions.get(session_id)
        if session is None:
            raise FSError("Session is invalid or expired. Please login again.")
        return session["username"]

    def _lookup(self, user, file_name, meta=None):
        """Resolve a file name: the user's own file first, otherwise another user's file."""
        if meta is None:
            meta = self._load_meta()
        files = meta["files"]
        own = f"{user}_{file_name}"
        own_rec = files.get(own)
        if own_rec is not None and own_rec.get("owner") == user and own_rec.get("name") == file_name:
            return own, own_rec
        for fid, rec in sorted(files.items()):
            if rec.get("name") == file_name and rec.get("owner") != user:
                return fid, rec
        raise FSError("File not found.")

    @staticmethod
    def _allowed(user, op, rec):
        if user == rec["owner"]:
            return True
        return op in ACCESS_RULES.get(rec.get("permission"), frozenset())

    def _check_access(self, user, op, fid, rec):
        allowed = self._allowed(user, op, rec)
        result = "GRANTED" if allowed else "DENIED"
        log_event(
            user,
            "PERMISSION_CHECK",
            fid,
            result,
            f"requested={op} permission={rec.get('permission')} owner={rec.get('owner')}",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _locations(self, fid, rec):
        return [
            s
            for s in self._servers()
            if self._server_healthy(s) and os.path.isfile(self._replica_path(s, rec["owner"], fid))
        ]

    def _write_replicas(self, owner, fid, data):
        written = []
        for server in self._servers():
            if not self._server_healthy(server):
                continue
            try:
                write_bytes_atomic(self._replica_path(server, owner, fid), data)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _scan_replicas(self, fid, rec):
        """Return {server: (status, data)} with status OK, CORRUPT, MISSING or UNAVAILABLE."""
        result = {}
        for server in self._servers():
            if not self._server_healthy(server):
                result[server] = ("UNAVAILABLE", None)
                continue
            path = self._replica_path(server, rec["owner"], fid)
            if not os.path.isfile(path):
                result[server] = ("MISSING", None)
                continue
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                result[server] = ("MISSING", None)
                continue
            status = "OK" if sha256_hex(data) == rec.get("checksum") else "CORRUPT"
            result[server] = (status, data)
        return result

    @staticmethod
    def _best_copy(scan):
        for status, data in scan.values():
            if status == "OK":
                return data
        return None

    def _repair(self, fid, rec, scan, good):
        """Rewrite MISSING or CORRUPT replicas on healthy servers from a good copy."""
        repaired = []
        for server, (status, _) in scan.items():
            if status not in ("MISSING", "CORRUPT") or not self._server_healthy(server):
                continue
            try:
                write_bytes_atomic(self._replica_path(server, rec["owner"], fid), good)
            except OSError:
                continue
            repaired.append(server)
            log_event(
                rec["owner"],
                "RECOVER_REPLICA",
                fid,
                "SUCCESS",
                f"server={server} previous_status={status}",
            )
        return repaired

    def _maybe_repair(self, fid, rec, scan, good):
        needs = any(
            st in ("MISSING", "CORRUPT") and self._server_healthy(s) for s, (st, _) in scan.items()
        )
        if not needs:
            return []
        lock = ResourceLock(fid, self._timeout())
        if not lock.acquire():
            return []
        try:
            return self._repair(fid, rec, scan, good)
        finally:
            lock.release()

    def _read_replicas(self, fid):
        for _ in range(RETRY_ATTEMPTS):
            rec = self._load_meta()["files"].get(fid)
            if rec is None:
                raise FSError("File not found.")
            scan = self._scan_replicas(fid, rec)
            good = self._best_copy(scan)
            if good is not None:
                self._maybe_repair(fid, rec, scan, good)
                return good
            time.sleep(RETRY_DELAY)
        raise FSError("No intact replica of this file is available.")

    # ------------------------------------------------------------------
    # Operation queue (temp/queue_<fid>.json)
    # ------------------------------------------------------------------
    @staticmethod
    def _queue_path(fid):
        return os.path.join(TEMP_DIR, f"queue_{fid}.json")

    def _queue_add(self, fid, operation, user):
        entry = {
            "id": uuid.uuid4().hex,
            "client_id": f"client_{os.getpid()}",
            "user": user,
            "timestamp": time.time(),
            "operation": operation,
            "status": "WAITING",
        }
        with StateLock():
            queue = load_json(self._queue_path(fid), [])
            if not isinstance(queue, list):
                queue = []
            queue.append(entry)
            save_json(self._queue_path(fid), queue[-QUEUE_MAX_ENTRIES:])
        return entry["id"]

    def _queue_update(self, fid, entry_id, status):
        with StateLock():
            queue = load_json(self._queue_path(fid), [])
            if not isinstance(queue, list):
                return
            for entry in queue:
                if entry.get("id") == entry_id:
                    entry["status"] = status
            save_json(self._queue_path(fid), queue)

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        """Authenticate a user and create a session. Returns the session id."""
        users = load_json(USERS_FILE, DEFAULT_USERS)
        if username not in users:
            log_event(username, "LOGIN_FAILED", "-", "FAILED", "reason=unknown_user")
            raise FSError("User not found.")
        if users[username].get("password") != password:
            log_event(username, "LOGIN_FAILED", "-", "FAILED", "reason=wrong_password")
            raise FSError("Incorrect password.")

        with StateLock():
            sessions = self._active_sessions(load_json(SESSIONS_FILE, {}))
            if len(sessions) >= int(self.system_config["max_clients"]):
                save_json(SESSIONS_FILE, sessions)
                log_event(username, "LOGIN_FAILED", "-", "FAILED", "reason=max_clients")
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": f"client_{os.getpid()}",
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": now_str(),
            }
            save_json(SESSIONS_FILE, sessions)

        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id[:8]}")
        return session_id

    def logout(self, session_id):
        """Terminate a session."""
        with StateLock():
            sessions = load_json(SESSIONS_FILE, {})
            if not isinstance(sessions, dict):
                sessions = {}
            session = sessions.pop(session_id, None)
            save_json(SESSIONS_FILE, sessions)
        user = session.get("username", "unknown") if isinstance(session, dict) else "unknown"
        log_event(user, "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        user = self._validate_session(session_id)
        validate_file_name(file_name)
        level = PERMISSION_INPUT.get(str(permission).lower())
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, or private.")
        fid = f"{user}_{file_name}"
        data = b""
        with StateLock():
            meta = self._load_meta()
            if fid in meta["files"]:
                raise FSError("File already exists.")
            self._write_replicas(user, fid, data)
            meta["files"][fid] = {
                "owner": user,
                "name": file_name,
                "permission": level,
                "size": 0,
                "checksum": sha256_hex(data),
                "created": now_str(),
                "modified": now_str(),
            }
            self._save_meta(meta)
        log_event(user, "CREATE_FILE", fid, "SUCCESS", f"permission={level}")
        return fid

    def read_file(self, session_id, file_name):
        """Return the text content of a file."""
        user = self._validate_session(session_id)
        fid, rec = self._lookup(user, file_name)
        self._check_access(user, "read", fid, rec)
        data = self._read_replicas(fid)
        log_event(user, "READ_FILE", fid, "SUCCESS", f"bytes={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        user = self._validate_session(session_id)
        data = content.encode("utf-8")
        if len(data) > int(self.system_config["max_file_size"]):
            raise FSError("File content exceeds the 500KB size limit.")

        meta = self._load_meta()
        fid, rec = self._lookup(user, file_name, meta)
        self._check_access(user, "write", fid, rec)

        entry_id = self._queue_add(fid, "WRITE", user)
        lock = ResourceLock(fid, self._timeout())
        if not lock.acquire():
            self._queue_update(fid, entry_id, "REJECTED")
            log_event(user, "WRITE_FILE", fid, "BUSY", "locked_by_another_process")
            raise FSError(BUSY_MESSAGE)

        status = "FAILED"
        try:
            self._queue_update(fid, entry_id, "RUNNING")
            self._write_replicas(rec["owner"], fid, data)
            with StateLock():
                meta = self._load_meta()
                current = meta["files"].get(fid)
                if current is None:
                    raise FSError("File not found.")
                current.update(
                    size=len(data),
                    checksum=sha256_hex(data),
                    modified=now_str(),
                )
                self._save_meta(meta)
            status = "DONE"
        finally:
            self._queue_update(fid, entry_id, status)
            lock.release()
        log_event(user, "WRITE_FILE", fid, "SUCCESS", f"bytes={len(data)}")

    def delete_file(self, session_id, file_name):
        user = self._validate_session(session_id)
        fid, rec = self._lookup(user, file_name)
        self._check_access(user, "delete", fid, rec)

        lock = ResourceLock(fid, self._timeout())
        if not lock.acquire():
            log_event(user, "DELETE_FILE", fid, "BUSY", "locked_by_another_process")
            raise FSError(BUSY_MESSAGE)
        try:
            for server in self._servers():
                if not self._server_healthy(server):
                    continue
                path = self._replica_path(server, rec["owner"], fid)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
            with StateLock():
                meta = self._load_meta()
                meta["files"].pop(fid, None)
                self._save_meta(meta)
        finally:
            lock.release()
        log_event(user, "DELETE_FILE", fid, "SUCCESS")

    def search(self, session_id, keyword):
        """Search file names across all storage locations (readable files only)."""
        user = self._validate_session(session_id)
        needle = keyword.lower()
        meta = self._load_meta()
        results = []
        for fid, rec in sorted(meta["files"].items()):
            if needle not in rec["name"].lower():
                continue
            if not self._allowed(user, "read", rec):
                continue
            results.append(
                {
                    "file": rec["name"],
                    "id": fid,
                    "owner": rec["owner"],
                    "permission": rec["permission"],
                    "locations": self._locations(fid, rec),
                }
            )
        log_event(user, "SEARCH", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id):
        """List files owned by the current user with their replica distribution."""
        user = self._validate_session(session_id)
        meta = self._load_meta()
        total = len(self._servers())
        result = []
        for fid, rec in sorted(meta["files"].items()):
            if rec["owner"] != user:
                continue
            result.append(
                {
                    "file": rec["name"],
                    "id": fid,
                    "permission": rec["permission"],
                    "size": rec.get("size", 0),
                    "locations": self._locations(fid, rec),
                    "total_replicas": total,
                }
            )
        return result

    def integrity(self, session_id):
        """Check existence and content of every replica, repairing damaged copies."""
        user = self._validate_session(session_id)
        meta = self._load_meta()
        reports = []
        for fid, rec in sorted(meta["files"].items()):
            lock = ResourceLock(fid, self._timeout())
            if not lock.acquire():
                reports.append({"file": fid, "status": "BUSY", "replicas": {}})
                continue
            try:
                scan = self._scan_replicas(fid, rec)
                good = self._best_copy(scan)
                replicas = {s: st for s, (st, _) in scan.items()}
                if good is None:
                    status = "LOST"
                else:
                    repaired = self._repair(fid, rec, scan, good)
                    for server in repaired:
                        replicas[server] = "REPAIRED"
                    if repaired:
                        status = "REPAIRED"
                    elif all(st == "OK" for st in replicas.values()):
                        status = "CONSISTENT"
                    else:
                        status = "DEGRADED"
            finally:
                lock.release()
            log_event(user, "INTEGRITY_CHECK", fid, status)
            reports.append({"file": fid, "status": status, "replicas": replicas})
        return reports

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def status(self):
        sessions = self._active_sessions(load_json(SESSIONS_FILE, {}))
        meta = self._load_meta()
        servers = {}
        for server in self._servers():
            healthy = self._server_healthy(server)
            count = 0
            if healthy:
                count = sum(
                    1
                    for fid, rec in meta["files"].items()
                    if os.path.isfile(self._replica_path(server, rec["owner"], fid))
                )
            servers[server] = {"status": "ONLINE" if healthy else "OFFLINE", "files": count}
        distribution = {fid: self._locations(fid, rec) for fid, rec in sorted(meta["files"].items())}
        return {
            "active_sessions": len(sessions),
            "max_clients": int(self.system_config["max_clients"]),
            "servers": servers,
            "distribution": distribution,
        }

    def config(self):
        return copy.deepcopy(self.system_config)

    def init_system(self):
        ensure_layout()
        self.system_config = self._load_system_config()
        log_event("system", "INIT", "-", "SUCCESS")

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/ contents) and keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        if os.path.isdir(TEMP_DIR):
            for entry in os.listdir(TEMP_DIR):
                if entry.startswith("queue_") or entry.endswith(".lock"):
                    try:
                        os.remove(os.path.join(TEMP_DIR, entry))
                    except OSError:
                        pass
        ensure_layout()
        with StateLock():
            save_json(PERMISSIONS_FILE, copy.deepcopy(DEFAULT_PERMISSIONS))
        log_event("system", "CLEANUP", "-", "SUCCESS")
