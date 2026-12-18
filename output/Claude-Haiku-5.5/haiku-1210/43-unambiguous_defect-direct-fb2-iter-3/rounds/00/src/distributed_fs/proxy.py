"""Proxy server: coordinates sessions, permissions, storage, locking and logging."""
import os
import re
import shutil
import time
import uuid

from distributed_fs import opqueue
from distributed_fs.config import (
    load_permissions,
    load_system_config,
    load_users,
    read_json,
    save_permissions,
    write_json,
)
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    INDEX_FILE,
    LOGS_DIR,
    SERVERS_DIR,
    SESSIONS_FILE,
    ensure_dirs,
)
from distributed_fs.permissions import DEFAULT_LEVEL, LEVELS, is_allowed
from distributed_fs.storage import StorageCluster, sha256_hex

NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
NOT_LOGGED_IN = "Not logged in. Please login first."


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
    def __init__(self):
        ensure_dirs()
        self.system_config = load_system_config()
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.stale_after = float(self.system_config.get("operation_timeout", 30))
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))

    # ------------------------------------------------------------------ helpers
    def _lock(self, name):
        return FileLock(name, stale_after=self.stale_after)

    @staticmethod
    def _load_index():
        index = read_json(INDEX_FILE, {})
        return index if isinstance(index, dict) else {}

    @staticmethod
    def _save_index(index):
        write_json(INDEX_FILE, index)

    @staticmethod
    def _load_sessions():
        data = read_json(SESSIONS_FILE, {"sessions": {}})
        if not isinstance(data, dict):
            data = {}
        if not isinstance(data.get("sessions"), dict):
            data["sessions"] = {}
        return data

    @staticmethod
    def _save_sessions(data):
        write_json(SESSIONS_FILE, data)

    @staticmethod
    def _prune_sessions(data):
        sessions = data["sessions"]
        for sid in list(sessions):
            if not _pid_alive(sessions[sid].get("pid")):
                del sessions[sid]

    def _session_info(self, session_id):
        if not session_id:
            raise FSError(NOT_LOGGED_IN)
        info = self._load_sessions()["sessions"].get(session_id)
        if info is None:
            raise FSError(NOT_LOGGED_IN)
        return info

    def _resolve(self, username, file_name):
        """Find a file: the user's own file first, otherwise another user's file of that name."""
        index = self._load_index()
        own = f"{username}_{file_name}"
        if own in index:
            return own, index[own]
        for fid in sorted(index):
            if index[fid].get("name") == file_name:
                return fid, index[fid]
        raise FSError("File not found.")

    def _check_permission(self, username, action, file_id, entry):
        level = load_permissions().get(file_id, DEFAULT_LEVEL)
        is_owner = entry.get("owner") == username
        allowed = is_allowed(level, action, is_owner)
        log_operation(
            username,
            "PERMISSION_CHECK",
            file_id,
            "GRANTED" if allowed else "DENIED",
            f"operation={action} permission={level}",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _repair_file(self, fid):
        """Verify replicas of one file and restore missing/corrupt copies.

        Returns (entry, statuses, restored_servers).
        """
        with self._lock("index"):
            index = self._load_index()
            entry = index.get(fid)
            if entry is None:
                return None, {}, []
            owner, sha = entry["owner"], entry["sha256"]
            statuses = self.storage.replica_status(owner, fid, sha)
            restored = []
            if any(v in ("missing", "corrupt") for v in statuses.values()):
                restored = self.storage.restore(owner, fid, statuses)
                if restored:
                    statuses = self.storage.replica_status(owner, fid, sha)
                    log_operation(
                        "system", "RECOVERY", fid, "OK", f"restored={','.join(restored)}"
                    )
            good = [s for s, v in statuses.items() if v == "ok"]
            if entry.get("replicas") != good:
                entry["replicas"] = good
                self._save_index(index)
            return entry, statuses, restored

    def _read_verified(self, fid, entry):
        candidates = list(entry.get("replicas", []))
        candidates += [s for s in self.storage.server_names if s not in candidates]
        for server in candidates:
            data = self.storage.read_bytes(server, entry["owner"], fid)
            if data is not None and sha256_hex(data) == entry["sha256"]:
                return data
        raise FSError("File content is unavailable on all storage servers.")

    # -------------------------------------------------------------- sessions
    def login(self, username, password):
        users = load_users()
        record = users.get(username)
        if record is None or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED")
            raise FSError("Invalid username or password.")
        with self._lock("sessions"):
            data = self._load_sessions()
            self._prune_sessions(data)
            if len(data["sessions"]) >= self.max_clients:
                log_operation(username, "LOGIN_REJECTED", "-", "FAILED", "max clients")
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            data["sessions"][session_id] = {
                "session_id": session_id,
                "client_id": f"client_{os.getpid()}",
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": _now(),
            }
            self._save_sessions(data)
        log_operation(username, "LOGIN_SUCCESS", "-", "OK", f"session={session_id[:8]}")
        return session_id

    def logout(self, session_id):
        with self._lock("sessions"):
            data = self._load_sessions()
            info = data["sessions"].pop(session_id, None)
            if info is None:
                raise FSError(NOT_LOGGED_IN)
            self._prune_sessions(data)
            self._save_sessions(data)
        log_operation(info.get("username"), "LOGOUT", "-", "OK", f"session={session_id[:8]}")

    # ----------------------------------------------------------- file ops
    def check_access(self, session_id, file_name, action):
        """Verify that the session's user may perform action on the file; return file id."""
        user = self._session_info(session_id)["username"]
        fid, entry = self._resolve(user, file_name)
        self._check_permission(user, action, fid, entry)
        return fid

    def create_file(self, session_id, file_name, permission=DEFAULT_LEVEL):
        info = self._session_info(session_id)
        user = info["username"]
        if not isinstance(file_name, str) or not NAME_RE.match(file_name):
            raise FSError(
                "Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters)."
            )
        if permission not in LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        fid = f"{user}_{file_name}"
        queue_path = opqueue.enqueue(info["client_id"], user, "CREATE_FILE", fid)
        status = "FAILED"
        try:
            with self._lock("index"):
                index = self._load_index()
                if fid in index:
                    raise FSError("File already exists.")
                written = self.storage.write_replicas(user, fid, b"")
                if not written:
                    raise FSError("No storage server is available.")
                now = _now()
                index[fid] = {
                    "owner": user,
                    "name": file_name,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "sha256": sha256_hex(b""),
                    "replicas": written,
                }
                self._save_index(index)
            with self._lock("permissions"):
                perms = load_permissions()
                perms[fid] = permission
                save_permissions(perms)
            status = "DONE"
        finally:
            opqueue.complete(queue_path, status)
        log_operation(user, "CREATE_FILE", fid, "OK", f"permission={permission}")
        return fid

    def read_file(self, session_id, file_name):
        info = self._session_info(session_id)
        user = info["username"]
        fid, entry = self._resolve(user, file_name)
        self._check_permission(user, "read", fid, entry)
        entry, _, _ = self._repair_file(fid)
        if entry is None:
            raise FSError("File not found.")
        data = self._read_verified(fid, entry)
        log_operation(user, "READ_FILE", fid, "OK", f"size={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        info = self._session_info(session_id)
        user = info["username"]
        fid, entry = self._resolve(user, file_name)
        self._check_permission(user, "write", fid, entry)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")

        file_lock = self._lock(f"file_{fid}")
        if not file_lock.acquire(wait=0):
            log_operation(user, "WRITE_FILE", fid, "BUSY", "locked by another process")
            raise FSError("File is being written by another process. Please retry later.")
        queue_path = opqueue.enqueue(info["client_id"], user, "WRITE_FILE", fid)
        status = "FAILED"
        try:
            with self._lock("index"):
                index = self._load_index()
                if fid not in index:
                    raise FSError("File not found.")
                meta = index[fid]
                written = self.storage.write_replicas(meta["owner"], fid, data)
                if not written:
                    raise FSError("No storage server is available.")
                meta.update(
                    size=len(data),
                    sha256=sha256_hex(data),
                    modified=_now(),
                    replicas=written,
                )
                self._save_index(index)
            status = "DONE"
        finally:
            file_lock.release()
            opqueue.complete(queue_path, status)
        log_operation(user, "WRITE_FILE", fid, "OK", f"size={len(data)}")

    def delete_file(self, session_id, file_name):
        info = self._session_info(session_id)
        user = info["username"]
        fid, entry = self._resolve(user, file_name)
        self._check_permission(user, "delete", fid, entry)

        file_lock = self._lock(f"file_{fid}")
        if not file_lock.acquire(wait=0):
            log_operation(user, "DELETE_FILE", fid, "BUSY", "locked by another process")
            raise FSError("File is being written by another process. Please retry later.")
        queue_path = opqueue.enqueue(info["client_id"], user, "DELETE_FILE", fid)
        status = "FAILED"
        try:
            with self._lock("index"):
                index = self._load_index()
                meta = index.get(fid)
                if meta is None:
                    raise FSError("File not found.")
                self.storage.remove_replicas(meta["owner"], fid)
                del index[fid]
                self._save_index(index)
            with self._lock("permissions"):
                perms = load_permissions()
                perms.pop(fid, None)
                save_permissions(perms)
            status = "DONE"
        finally:
            file_lock.release()
            opqueue.complete(queue_path, status)
        log_operation(user, "DELETE_FILE", fid, "OK")

    def search(self, session_id, keyword):
        user = self._session_info(session_id)["username"]
        keyword = (keyword or "").lower()
        index = self._load_index()
        perms = load_permissions()
        results = []
        for fid in sorted(index):
            meta = index[fid]
            if keyword not in meta.get("name", "").lower() and keyword not in fid.lower():
                continue
            is_owner = meta.get("owner") == user
            level = perms.get(fid, DEFAULT_LEVEL)
            if not is_allowed(level, "read", is_owner):
                continue
            results.append(
                {
                    "file_id": fid,
                    "name": meta.get("name"),
                    "owner": meta.get("owner"),
                    "locations": list(meta.get("replicas", [])),
                }
            )
        log_operation(user, "SEARCH", keyword or "*", "OK", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        user = self._session_info(session_id)["username"]
        owner = owner or user
        index = self._load_index()
        perms = load_permissions()
        result = []
        for fid in sorted(index):
            meta = index[fid]
            if meta.get("owner") != owner:
                continue
            result.append(
                {
                    "file_id": fid,
                    "name": meta.get("name"),
                    "owner": owner,
                    "permission": perms.get(fid, DEFAULT_LEVEL),
                    "size": meta.get("size", 0),
                    "replicas": self.storage.replica_status(owner, fid, meta.get("sha256")),
                }
            )
        log_operation(user, "LIST_FILES", owner, "OK", f"files={len(result)}")
        return result

    # ----------------------------------------------------------- system ops
    def integrity_check(self, session_id=None):
        results = []
        for fid in sorted(self._load_index()):
            entry, statuses, restored = self._repair_file(fid)
            if entry is None:
                continue
            ok = [s for s, v in statuses.items() if v == "ok"]
            bad = [s for s, v in statuses.items() if v != "ok"]
            if not ok:
                state = "LOST"
            elif bad:
                state = "DEGRADED"
            elif restored:
                state = "REPAIRED"
            else:
                state = "CONSISTENT"
            results.append(
                {
                    "file_id": fid,
                    "name": entry.get("name"),
                    "owner": entry.get("owner"),
                    "status": state,
                    "replicas": statuses,
                    "restored": restored,
                }
            )
        log_operation("system", "INTEGRITY_CHECK", "-", "OK", f"files={len(results)}")
        return results

    def status(self, session_id=None):
        data = self._load_sessions()
        clients = []
        for info in data["sessions"].values():
            if _pid_alive(info.get("pid")):
                clients.append(
                    {
                        "client_id": info.get("client_id"),
                        "username": info.get("username"),
                        "pid": info.get("pid"),
                        "login_time": info.get("login_time"),
                    }
                )
        index = self._load_index()
        servers = {}
        for name in self.storage.server_names:
            count = sum(1 for m in index.values() if name in m.get("replicas", []))
            servers[name] = {"healthy": self.storage.is_healthy(name), "files": count}
        files = {
            fid: {"owner": m.get("owner"), "replicas": list(m.get("replicas", []))}
            for fid, m in sorted(index.items())
        }
        return {
            "clients": clients,
            "max_clients": self.max_clients,
            "servers": servers,
            "files": files,
        }

    def init_system(self):
        ensure_dirs()
        self.system_config = load_system_config()
        load_users()
        log_operation("system", "INIT", "-", "OK")
        return "System initialized."

    def cleanup(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_dirs()
        log_operation("system", "CLEANUP", "-", "OK")
