"""Proxy server: sessions, permissions, replication, recovery and logging."""

import contextlib
import os
import shutil
import time
import uuid

from distributed_fs import config, paths
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.storage import StorageManager, checksum

READ_PERMS = ("full", "writable", "readonly")
WRITE_PERMS = ("full", "writable")
DELETE_PERMS = ("full",)
BUSY_MESSAGE = "File is being written by another process, please retry later."
STATE_LOCK_WAIT = 5.0


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _pid_alive(pid):
    """Best-effort liveness check used to prune sessions of dead clients."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid() or os.name == "nt":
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


def _fmt_status(status):
    return ",".join(f"{server}={state}" for server, state in sorted(status.items()))


def _clear_dir(path):
    """Delete the contents of a directory but keep the directory itself."""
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
    """Central service used by every client process.

    All state is kept on disk (config/, servers/, temp/, logs/) so that several
    client processes can share one system safely through file locks.
    """

    def __init__(self):
        paths.ensure_base_dirs()
        config.ensure_config_files()
        self.system_config = config.load_system_config()
        self.storage = StorageManager(paths.SERVER_NAMES)
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    @contextlib.contextmanager
    def _state_lock(self):
        lock = FileLock("state", owner="proxy", stale_after=self.operation_timeout)
        if not lock.acquire(wait=STATE_LOCK_WAIT):
            raise FSError("System is busy, please retry later.")
        try:
            yield
        finally:
            lock.release()

    def _file_lock(self, key, owner="proxy"):
        return FileLock(f"write_{key}", owner=owner, stale_after=self.operation_timeout)

    def _load_meta(self):
        return config.load_json(paths.METADATA_FILE, {})

    def _save_meta(self, meta):
        config.save_json(paths.METADATA_FILE, meta)

    def _load_perms(self):
        return config.load_json(paths.PERMISSIONS_FILE, {})

    def _save_perms(self, perms):
        config.save_json(paths.PERMISSIONS_FILE, perms)

    def _load_sessions(self):
        return config.load_json(paths.SESSIONS_FILE, {})

    def _save_sessions(self, sessions):
        config.save_json(paths.SESSIONS_FILE, sessions)

    def _prune_sessions(self, sessions):
        """Remove sessions that are offline or whose client process died."""
        changed = False
        for sid in list(sessions):
            entry = sessions[sid]
            if entry.get("status") != "online" or not _pid_alive(entry.get("pid")):
                del sessions[sid]
                changed = True
        return changed

    def _require_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        entry = self._load_sessions().get(session_id)
        if not entry or entry.get("status") != "online":
            raise FSError("Session expired or invalid. Please login again.")
        return entry

    def _enqueue(self, sess, operation, target):
        """Write an operation queue file in temp/. These files are kept."""
        os.makedirs(paths.TEMP_DIR, exist_ok=True)
        stamp = time.time_ns()
        name = f"queue_{sess['client_id']}_{stamp}_{operation}.json"
        config.save_json(os.path.join(paths.TEMP_DIR, name), {
            "client_id": sess["client_id"],
            "username": sess["username"],
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
        })

    def _log_fail(self, sess, operation, target, reason):
        log_operation(user=sess["username"], client_id=sess["client_id"],
                      operation=operation, target=target, result="FAILED", detail=reason)

    @staticmethod
    def _validate_name(name):
        if (not name or name in (".", "..") or name.strip() != name
                or any(c in name for c in "/\\\x00") or len(name) > 128):
            raise FSError("Invalid file name.")

    @staticmethod
    def _resolve(meta, username, file_name):
        """Prefer the current user's file, otherwise another user's file."""
        own = f"{username}_{file_name}"
        if own in meta:
            return own
        matches = sorted(k for k, v in meta.items() if v.get("name") == file_name)
        return matches[0] if matches else None

    def _permission_of(self, key):
        return self._load_perms().get(key, "private")

    def _check(self, sess, key, entry, action):
        """Verify permission for an action and record the verdict in the log."""
        user = sess["username"]
        level = self._permission_of(key)
        owner = entry["owner"]
        if owner == user:
            allowed = True
        elif action == "read":
            allowed = level in READ_PERMS
        elif action == "write":
            allowed = level in WRITE_PERMS
        else:
            allowed = level in DELETE_PERMS
        verdict = "GRANTED" if allowed else "DENIED"
        log_operation(user=user, client_id=sess["client_id"], operation="PERMISSION_CHECK",
                      target=key, permission=level, result=verdict,
                      detail=f"action={action} owner={owner}")
        if not allowed:
            raise FSError("Permission denied.")

    def _inspect(self, owner, key, expected, repair):
        """Check every replica against the expected checksum.

        Returns (status per server, good content or None, list of repaired servers).
        """
        status = {}
        good = None
        for server in self.storage.servers:
            if not self.storage.is_online(server):
                status[server] = "OFFLINE"
                continue
            data = self.storage.read_bytes(server, owner, key)
            if data is None:
                status[server] = "MISSING"
            elif checksum(data) != expected:
                status[server] = "CORRUPT"
            else:
                status[server] = "OK"
                if good is None:
                    good = data
        repaired = []
        if good is not None and repair:
            for server, state in status.items():
                if state in ("MISSING", "CORRUPT"):
                    if self.storage.write_replica(server, owner, key, good):
                        status[server] = "OK"
                        repaired.append(server)
        return status, good, repaired

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, client_id, username, password):
        """Authenticate a user and create a session. Returns the session ID."""
        users = config.load_users()
        if username not in users or users[username] != password:
            log_operation(user=username, client_id=client_id, operation="LOGIN_FAILED",
                          result="FAILED", detail="invalid credentials")
            raise FSError("Invalid username or password.")
        with self._state_lock():
            sessions = self._load_sessions()
            self._prune_sessions(sessions)
            if any(s.get("client_id") == str(client_id) for s in sessions.values()):
                self._save_sessions(sessions)
                raise FSError("This client is already logged in.")
            online = sum(1 for s in sessions.values() if s.get("status") == "online")
            if online >= self.max_clients:
                self._save_sessions(sessions)
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": str(client_id),
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": _now(),
            }
            self._save_sessions(sessions)
        log_operation(user=username, client_id=client_id, operation="LOGIN_SUCCESS",
                      result="SUCCESS")
        return session_id

    def logout(self, session_id):
        sess = self._require_session(session_id)
        with self._state_lock():
            sessions = self._load_sessions()
            sessions.pop(session_id, None)
            self._save_sessions(sessions)
        log_operation(user=sess["username"], client_id=sess["client_id"],
                      operation="LOGOUT", result="SUCCESS")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        sess = self._require_session(session_id)
        user = sess["username"]
        self._validate_name(file_name)
        if permission not in config.PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        key = f"{user}_{file_name}"
        self._enqueue(sess, "CREATE_FILE", key)
        with self._state_lock():
            meta = self._load_meta()
            if key in meta:
                self._log_fail(sess, "CREATE_FILE", key, "file already exists")
                raise FSError("File already exists.")
            written = self.storage.write_all(user, key, b"")
            if not written:
                self._log_fail(sess, "CREATE_FILE", key, "no storage server available")
                raise FSError("No storage server is available.")
            meta[key] = {
                "owner": user,
                "name": file_name,
                "created": _now(),
                "modified": _now(),
                "size": 0,
                "checksum": checksum(b""),
                "replicas": written,
            }
            self._save_meta(meta)
            perms = self._load_perms()
            perms[key] = permission
            self._save_perms(perms)
        log_operation(user=user, client_id=sess["client_id"], operation="CREATE_FILE",
                      target=key, result="SUCCESS", permission=permission,
                      detail=f"replicas={','.join(written)}")

    def read_file(self, session_id, file_name):
        sess = self._require_session(session_id)
        user = sess["username"]
        self._validate_name(file_name)
        meta = self._load_meta()
        key = self._resolve(meta, user, file_name)
        if key is None:
            self._log_fail(sess, "READ_FILE", f"{user}_{file_name}", "file not found")
            raise FSError("File not found.")
        entry = meta[key]
        self._check(sess, key, entry, "read")
        self._enqueue(sess, "READ_FILE", key)
        owner, expected = entry["owner"], entry["checksum"]

        status, data, repaired = self._inspect(owner, key, expected, repair=False)
        if data is not None and any(state != "OK" for state in status.values()):
            lock = self._file_lock(key, owner=sess["client_id"])
            if lock.acquire(0):
                try:
                    status, data, repaired = self._inspect(owner, key, expected, repair=True)
                finally:
                    lock.release()
        if data is None:
            if self._file_lock(key).is_locked():
                raise FSError(BUSY_MESSAGE)
            self._log_fail(sess, "READ_FILE", key, f"no valid replica {_fmt_status(status)}")
            raise FSError("No valid replica is available for this file.")
        if repaired:
            log_operation(user=user, client_id=sess["client_id"], operation="RECOVER_FILE",
                          target=key, result="SUCCESS", detail=f"repaired={','.join(repaired)}")
        log_operation(user=user, client_id=sess["client_id"], operation="READ_FILE",
                      target=key, result="SUCCESS", permission=self._permission_of(key),
                      detail=_fmt_status(status))
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        sess = self._require_session(session_id)
        user = sess["username"]
        self._validate_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        meta = self._load_meta()
        key = self._resolve(meta, user, file_name)
        if key is None:
            self._log_fail(sess, "WRITE_FILE", f"{user}_{file_name}", "file not found")
            raise FSError("File not found.")
        entry = meta[key]
        self._check(sess, key, entry, "write")
        self._enqueue(sess, "WRITE_FILE", key)
        lock = self._file_lock(key, owner=sess["client_id"])
        if not lock.acquire(0):
            self._log_fail(sess, "WRITE_FILE", key, "file locked by another process")
            raise FSError(BUSY_MESSAGE)
        try:
            written = self.storage.write_all(entry["owner"], key, data)
            if not written:
                self._log_fail(sess, "WRITE_FILE", key, "no storage server available")
                raise FSError("No storage server is available.")
            with self._state_lock():
                meta = self._load_meta()
                if key in meta:
                    meta[key].update({
                        "modified": _now(),
                        "size": len(data),
                        "checksum": checksum(data),
                        "replicas": written,
                    })
                    self._save_meta(meta)
        finally:
            lock.release()
        log_operation(user=user, client_id=sess["client_id"], operation="WRITE_FILE",
                      target=key, result="SUCCESS", permission=self._permission_of(key),
                      detail=f"size={len(data)} replicas={','.join(written)}")

    def delete_file(self, session_id, file_name):
        sess = self._require_session(session_id)
        user = sess["username"]
        self._validate_name(file_name)
        meta = self._load_meta()
        key = self._resolve(meta, user, file_name)
        if key is None:
            self._log_fail(sess, "DELETE_FILE", f"{user}_{file_name}", "file not found")
            raise FSError("File not found.")
        entry = meta[key]
        self._check(sess, key, entry, "delete")
        self._enqueue(sess, "DELETE_FILE", key)
        lock = self._file_lock(key, owner=sess["client_id"])
        if not lock.acquire(0):
            self._log_fail(sess, "DELETE_FILE", key, "file locked by another process")
            raise FSError(BUSY_MESSAGE)
        try:
            self.storage.delete_all(entry["owner"], key)
            with self._state_lock():
                meta = self._load_meta()
                meta.pop(key, None)
                self._save_meta(meta)
                perms = self._load_perms()
                perms.pop(key, None)
                self._save_perms(perms)
        finally:
            lock.release()
        log_operation(user=user, client_id=sess["client_id"], operation="DELETE_FILE",
                      target=key, result="SUCCESS")

    def search_files(self, session_id, keyword):
        """Search all storage servers for file names containing ``keyword``."""
        sess = self._require_session(session_id)
        user = sess["username"]
        needle = (keyword or "").strip().lower()
        if not needle:
            raise FSError("Please provide a keyword.")
        meta = self._load_meta()
        perms = self._load_perms()
        results = []
        for key in sorted(meta):
            entry = meta[key]
            if needle not in entry["name"].lower():
                continue
            level = perms.get(key, "private")
            accessible = entry["owner"] == user or level in READ_PERMS
            results.append({
                "file": entry["name"],
                "owner": entry["owner"],
                "key": key,
                "permission": level,
                "accessible": accessible,
                "locations": self.storage.existing(entry["owner"], key),
            })
        log_operation(user=user, client_id=sess["client_id"], operation="SEARCH_FILE",
                      target=keyword, result="SUCCESS", detail=f"matches={len(results)}")
        return results

    def list_files(self, session_id, target_user=None):
        """List files owned by ``target_user`` (default: current user)."""
        sess = self._require_session(session_id)
        user = sess["username"]
        target = target_user or user
        if target != user and target not in config.load_users():
            raise FSError("User not found.")
        meta = self._load_meta()
        perms = self._load_perms()
        results = []
        for key in sorted(meta):
            entry = meta[key]
            if entry["owner"] != target:
                continue
            distribution = {
                server: self.storage.replica_status(server, entry["owner"], key)
                for server in self.storage.servers
            }
            results.append({
                "file": entry["name"],
                "key": key,
                "permission": perms.get(key, "private"),
                "size": entry.get("size", 0),
                "distribution": distribution,
            })
        log_operation(user=user, client_id=sess["client_id"], operation="LIST_FILES",
                      target=target, result="SUCCESS", detail=f"count={len(results)}")
        return results

    def integrity_check(self):
        """Verify every file on every replica and repair damaged copies."""
        meta = self._load_meta()
        results = []
        for key in sorted(meta):
            entry = meta[key]
            lock = self._file_lock(key, owner="integrity")
            if not lock.acquire(0):
                results.append({"file": key, "verdict": "BUSY", "replicas": {}})
                continue
            try:
                status, data, repaired = self._inspect(
                    entry["owner"], key, entry["checksum"], repair=True)
            finally:
                lock.release()
            if data is None:
                verdict = "UNRECOVERABLE"
            elif all(state == "OK" for state in status.values()):
                verdict = "REPAIRED" if repaired else "CONSISTENT"
            else:
                verdict = "DEGRADED"
            results.append({"file": key, "verdict": verdict, "replicas": status})
        log_operation(user="-", client_id="-", operation="INTEGRITY_CHECK",
                      result="SUCCESS", detail=f"files={len(results)}")
        return results

    def system_status(self):
        """Return active clients, storage server state and file distribution."""
        with self._state_lock():
            sessions = self._load_sessions()
            if self._prune_sessions(sessions):
                self._save_sessions(sessions)
        active = [
            {"client_id": s["client_id"], "username": s["username"],
             "login_time": s.get("login_time", "-")}
            for _, s in sorted(sessions.items(), key=lambda kv: kv[1].get("login_time", ""))
            if s.get("status") == "online"
        ]
        servers = {s: ("ONLINE" if self.storage.is_online(s) else "OFFLINE")
                   for s in self.storage.servers}
        meta = self._load_meta()
        distribution = {s: 0 for s in self.storage.servers}
        for key, entry in meta.items():
            for server in self.storage.existing(entry["owner"], key):
                distribution[server] += 1
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "servers": servers,
            "files_per_server": distribution,
            "total_files": len(meta),
        }

    def get_config(self):
        """Return the core system parameters."""
        return {
            "storage_servers": len(self.storage.servers),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
            "max_file_size": self.max_file_size,
        }

    def init_system(self):
        """Create the directory structure and default configuration."""
        paths.ensure_base_dirs()
        config.ensure_config_files()

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) and keep config/."""
        _clear_dir(paths.SERVERS_DIR)
        _clear_dir(paths.CLIENTS_DIR)
        _clear_dir(paths.LOGS_DIR)
        paths.ensure_base_dirs()
