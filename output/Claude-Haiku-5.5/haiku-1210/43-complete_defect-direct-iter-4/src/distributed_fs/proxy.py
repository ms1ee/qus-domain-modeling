"""Proxy server: authentication, sessions, permissions, queueing,
replicated storage on the storage servers, caching support data, and
system administration commands.
"""
import copy
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from contextlib import contextmanager

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
MAX_FILE_BYTES = 500 * 1024
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")

DEFAULT_SYSTEM_CONFIG = {
    "storage_servers": ["server1", "server2"],
    "max_clients": 3,
    "cache_size": 5,
    "operation_timeout": 30,
    "max_file_size": MAX_FILE_BYTES,
    "replica_count": 2,
}

DEFAULT_USERS = {
    "users": {
        "user1": {"password": "password123"},
        "user2": {"password": "password234"},
        "user3": {"password": "password345"},
    }
}


def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return copy.deepcopy(default)


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp_path, path)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _pid_alive(pid):
    """Best-effort check whether a process still exists."""
    if not isinstance(pid, int):
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True  # Signal 0 is not safe on Windows; rely on logout/exit.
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
    """Single entry point used by clients for every file and system operation."""

    def __init__(self):
        paths.ensure_base_dirs()
        if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
            _write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
        config = _read_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
        for key, value in DEFAULT_SYSTEM_CONFIG.items():
            config.setdefault(key, value)
        self.system_config = config

        if not os.path.isfile(paths.USERS_FILE):
            _write_json(paths.USERS_FILE, DEFAULT_USERS)
        users_doc = _read_json(paths.USERS_FILE, DEFAULT_USERS)
        self.users = users_doc.get("users", {})

        if not os.path.isfile(paths.METADATA_FILE):
            _write_json(paths.METADATA_FILE, {})

        self.servers = list(config["storage_servers"])
        self.timeout = float(config["operation_timeout"])
        self.max_clients = int(config["max_clients"])
        self.max_file_size = int(config["max_file_size"])

    # ------------------------------------------------------------------
    # Locks, sessions and metadata helpers
    # ------------------------------------------------------------------
    @contextmanager
    def _guard(self, name, wait=5.0):
        lock = FileLock(os.path.join(paths.LOCK_DIR, f"{name}.lock"),
                        stale_after=self.timeout)
        try:
            lock.acquire(wait=wait)
        except TimeoutError:
            raise FSError("System is busy, please retry later.")
        try:
            yield
        finally:
            lock.release()

    def _file_lock(self, fid):
        return FileLock(os.path.join(paths.LOCK_DIR, f"{fid}.lock"),
                        stale_after=self.timeout)

    @staticmethod
    def _load_sessions():
        return _read_json(paths.SESSIONS_FILE, {})

    @staticmethod
    def _save_sessions(sessions):
        _write_json(paths.SESSIONS_FILE, sessions)

    @staticmethod
    def _prune_sessions(sessions):
        return {sid: info for sid, info in sessions.items()
                if _pid_alive(info.get("pid"))}

    def _session_info(self, session_id):
        info = self._load_sessions().get(session_id) if session_id else None
        if not info or info.get("status") != "online":
            raise FSError("Not logged in. Please login first.")
        return info

    @staticmethod
    def _load_index():
        return _read_json(paths.METADATA_FILE, {})

    @staticmethod
    def _save_index(index):
        _write_json(paths.METADATA_FILE, index)

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_RE.fullmatch(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' "
                          "(up to 100 characters, starting with a letter or digit).")

    def _enqueue(self, info, operation, target):
        """Write an operation queue file in temp/queue/ (kept after completion)."""
        os.makedirs(paths.QUEUE_DIR, exist_ok=True)
        entry = {
            "client_id": info.get("client_id"),
            "username": info.get("username"),
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "pid": os.getpid(),
            "status": "pending",
        }
        name = f"{time.time_ns()}_c{info.get('client_id')}_{uuid.uuid4().hex[:8]}.json"
        path = os.path.join(paths.QUEUE_DIR, name)
        _write_json(path, entry)
        return path, entry

    @staticmethod
    def _finish(path, entry, status):
        entry["status"] = status
        entry["finished"] = time.time()
        try:
            _write_json(path, entry)
        except OSError:
            pass

    # ------------------------------------------------------------------
    # Storage server helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _server_dir(server):
        return os.path.join(paths.SERVERS_DIR, server)

    def _server_available(self, server):
        path = self._server_dir(server)
        return os.path.isdir(path) and os.access(path, os.W_OK)

    def _replica_path(self, server, owner, fid):
        return os.path.join(self._server_dir(server), owner, fid)

    def _inspect_replica(self, server, owner, fid, checksum):
        """Return (status, raw_bytes_or_None) for one replica."""
        if not self._server_available(server):
            return "UNAVAILABLE", None
        path = self._replica_path(server, owner, fid)
        if not os.path.isfile(path):
            return "MISSING", None
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError:
            return "MISSING", None
        if _sha256(raw) != checksum:
            return "CORRUPT", None
        return "OK", raw

    def _write_replica(self, server, owner, fid, data):
        if not self._server_available(server):
            return False
        path = self._replica_path(server, owner, fid)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp_path = path + ".tmp"
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
        except OSError:
            return False
        return True

    def _remove_replica(self, server, owner, fid):
        path = self._replica_path(server, owner, fid)
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass

    def _sync_replicas(self, fid, meta, repair=True):
        """Check every replica of a file and repair damaged ones.

        Returns (good_bytes_or_None, {server: status}, [repaired_servers]).
        """
        owner = meta["owner"]
        checksum = meta.get("checksum")
        statuses = {}
        good = None
        for server in self.servers:
            status, raw = self._inspect_replica(server, owner, fid, checksum)
            statuses[server] = status
            if status == "OK" and good is None:
                good = raw
        if good is None:
            return None, statuses, []
        repaired = []
        if repair:
            for server in self.servers:
                if statuses[server] in ("MISSING", "CORRUPT"):
                    if self._write_replica(server, owner, fid, good):
                        statuses[server] = "RECOVERED"
                        repaired.append(server)
        return good, statuses, repaired

    # ------------------------------------------------------------------
    # Permission helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _is_allowed(user, owner, permission, operation):
        if user == owner:
            return True
        if operation == "read":
            return permission in ("full", "writable", "readonly")
        if operation == "write":
            return permission in ("full", "writable")
        if operation == "delete":
            return permission == "full"
        return False

    def _resolve(self, index, user, file_name):
        """Resolve a file name to (file_id, metadata).

        The current user's own file wins; otherwise a unique file of another
        user with the same name is used.
        """
        self._validate_name(file_name)
        own = f"{user}_{file_name}"
        if own in index:
            return own, index[own]
        matches = sorted(fid for fid, meta in index.items()
                         if meta.get("file_name") == file_name)
        if not matches:
            raise FSError(f"File not found: {file_name}")
        if len(matches) > 1:
            raise FSError(f"Ambiguous file name '{file_name}'; matches: "
                          f"{', '.join(matches)}")
        return matches[0], index[matches[0]]

    def _authorize(self, user, file_name, operation):
        """Verify permission for an operation and log the verification."""
        index = self._load_index()
        fid, meta = self._resolve(index, user, file_name)
        permission = meta.get("permission")
        allowed = self._is_allowed(user, meta["owner"], permission, operation)
        log_operation(user, "PERMISSION_CHECK", fid,
                      "GRANTED" if allowed else "DENIED",
                      permission=permission,
                      detail=f"requested={operation}")
        if not allowed:
            raise FSError("Permission denied.")
        return fid, meta

    # ------------------------------------------------------------------
    # Authentication and sessions
    # ------------------------------------------------------------------
    def login(self, username, password):
        """Authenticate a user and create a session. Returns the session id."""
        user = self.users.get(username) if isinstance(username, str) else None
        if user is None:
            log_operation(username, "LOGIN_FAILED", None, "FAILED",
                          detail="unknown user")
            raise FSError("Login failed: user does not exist.")
        if user.get("password") != password:
            log_operation(username, "LOGIN_FAILED", None, "FAILED",
                          detail="incorrect password")
            raise FSError("Login failed: incorrect password.")

        with self._guard("sessions"):
            sessions = self._prune_sessions(self._load_sessions())
            active = [info for info in sessions.values()
                      if info.get("status") == "online"]
            if len(active) >= self.max_clients:
                log_operation(username, "LOGIN_FAILED", None, "FAILED",
                              detail="maximum number of clients reached")
                raise FSError("Maximum number of clients reached.")
            used = {info.get("client_id") for info in active}
            client_id = next(c for c in range(1, self.max_clients + 1)
                             if c not in used)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.time(),
            }
            self._save_sessions(sessions)

        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS",
                      detail=f"client_id={client_id}")
        return session_id

    def logout(self, session_id):
        """End a session."""
        with self._guard("sessions"):
            sessions = self._load_sessions()
            info = sessions.pop(session_id, None) if session_id else None
            if info is None:
                raise FSError("Not logged in.")
            self._save_sessions(self._prune_sessions(sessions))
        log_operation(info.get("username"), "LOGOUT", None, "SUCCESS")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        """Create an empty file with the given permission level. Returns file id."""
        info = self._session_info(session_id)
        user = info["username"]
        self._validate_name(file_name)
        level = str(permission).lower()
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Choose one of: "
                          "full, writable, readonly, private.")
        fid = f"{user}_{file_name}"
        queue_path, entry = self._enqueue(info, "CREATE_FILE", fid)
        try:
            with self._guard("index"):
                index = self._load_index()
                if fid in index:
                    raise FSError("File already exists.")
                written = [s for s in self.servers
                           if self._write_replica(s, user, fid, b"")]
                if not written:
                    raise FSError("No storage server is available.")
                now = time.time()
                index[fid] = {
                    "owner": user,
                    "file_name": file_name,
                    "permission": level,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": _sha256(b""),
                    "replicas": written,
                }
                self._save_index(index)
        except FSError as exc:
            self._finish(queue_path, entry, "failed")
            log_operation(user, "CREATE_FILE", fid, "FAILED",
                          permission=level, detail=exc.message)
            raise
        self._finish(queue_path, entry, "completed")
        log_operation(user, "CREATE_FILE", fid, "SUCCESS", permission=level)
        return fid

    def read_file(self, session_id, file_name):
        """Return the text content of a file (checks permission first)."""
        info = self._session_info(session_id)
        user = info["username"]
        fid, meta = self._authorize(user, file_name, "read")
        # Do not repair replicas while a writer holds the file lock.
        repair = not os.path.exists(os.path.join(paths.LOCK_DIR, f"{fid}.lock"))
        good, statuses, repaired = self._sync_replicas(fid, meta, repair=repair)
        if good is None:
            log_operation(user, "READ_FILE", fid, "FAILED",
                          detail="no healthy replica")
            raise FSError("No healthy replica available for this file.")
        if repaired:
            log_operation(user, "RECOVERY", fid, "RECOVERED",
                          detail="restored from healthy copy: " + ", ".join(repaired))
        log_operation(user, "READ_FILE", fid, "SUCCESS")
        return good.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        """Synchronously write content to all available replicas.

        Returns the new content checksum.
        """
        info = self._session_info(session_id)
        user = info["username"]
        fid, _ = self._authorize(user, file_name, "write")
        data = str(content).encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        queue_path, entry = self._enqueue(info, "WRITE_FILE", fid)
        lock = self._file_lock(fid)
        if not lock.try_acquire():
            self._finish(queue_path, entry, "busy")
            log_operation(user, "WRITE_FILE", fid, "BUSY",
                          detail="file is being written by another process")
            raise FSError("File is being written by another process, please retry later.")
        checksum = _sha256(data)
        try:
            with self._guard("index"):
                index = self._load_index()
                meta = index.get(fid)
                if meta is None:
                    raise FSError("File not found.")
                written = [s for s in self.servers
                           if self._write_replica(s, meta["owner"], fid, data)]
                if not written:
                    raise FSError("No storage server is available.")
                meta.update(size=len(data), checksum=checksum,
                            replicas=written, modified=time.time())
                index[fid] = meta
                self._save_index(index)
        except FSError as exc:
            self._finish(queue_path, entry, "failed")
            log_operation(user, "WRITE_FILE", fid, "FAILED", detail=exc.message)
            raise
        finally:
            lock.release()
        self._finish(queue_path, entry, "completed")
        log_operation(user, "WRITE_FILE", fid, "SUCCESS", detail=f"size={len(data)}")
        return checksum

    def delete_file(self, session_id, file_name):
        """Delete a file from all storage servers."""
        info = self._session_info(session_id)
        user = info["username"]
        fid, _ = self._authorize(user, file_name, "delete")
        queue_path, entry = self._enqueue(info, "DELETE_FILE", fid)
        lock = self._file_lock(fid)
        if not lock.try_acquire():
            self._finish(queue_path, entry, "busy")
            log_operation(user, "DELETE_FILE", fid, "BUSY",
                          detail="file is being written by another process")
            raise FSError("File is being written by another process, please retry later.")
        try:
            with self._guard("index"):
                index = self._load_index()
                meta = index.get(fid)
                if meta is None:
                    raise FSError("File not found.")
                for server in self.servers:
                    self._remove_replica(server, meta["owner"], fid)
                del index[fid]
                self._save_index(index)
        except FSError as exc:
            self._finish(queue_path, entry, "failed")
            log_operation(user, "DELETE_FILE", fid, "FAILED", detail=exc.message)
            raise
        finally:
            lock.release()
        self._finish(queue_path, entry, "completed")
        log_operation(user, "DELETE_FILE", fid, "SUCCESS")

    def check_access(self, session_id, file_name, operation):
        """Verify permission for an operation without performing it.

        Returns a dict with file_id, owner, permission and checksum.
        """
        info = self._session_info(session_id)
        if operation not in ("read", "write", "delete"):
            raise FSError("Unsupported operation.")
        fid, meta = self._authorize(info["username"], file_name, operation)
        return {
            "file_id": fid,
            "owner": meta["owner"],
            "permission": meta.get("permission"),
            "checksum": meta.get("checksum"),
        }

    def search_files(self, session_id, keyword):
        """Search all storage server locations for visible files by name."""
        info = self._session_info(session_id)
        user = info["username"]
        needle = str(keyword).lower()
        index = self._load_index()
        results = {}
        for server in self.servers:
            base = self._server_dir(server)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for fn in os.listdir(owner_dir):
                    if fn.endswith(".tmp"):
                        continue
                    meta = index.get(fn)
                    if meta is None:
                        continue
                    if not self._is_allowed(user, meta["owner"],
                                            meta.get("permission"), "read"):
                        continue
                    if needle not in meta.get("file_name", "").lower():
                        continue
                    entry = results.setdefault(fn, {
                        "file_id": fn,
                        "owner": meta["owner"],
                        "file_name": meta["file_name"],
                        "permission": meta.get("permission"),
                        "locations": [],
                    })
                    entry["locations"].append(server)
        found = [results[k] for k in sorted(results)]
        log_operation(user, "SEARCH_FILES", str(keyword), "SUCCESS",
                      detail=f"matches={len(found)}")
        return found

    def list_files(self, session_id, owner=None):
        """List files of a user (default: current user) with replica distribution."""
        info = self._session_info(session_id)
        user = info["username"]
        target = owner or user
        if target not in self.users:
            raise FSError(f"Unknown user: {target}")
        index = self._load_index()
        rows = []
        for fid in sorted(index):
            meta = index[fid]
            if meta.get("owner") != target:
                continue
            if not self._is_allowed(user, meta["owner"], meta.get("permission"), "read"):
                continue
            distribution = {}
            for server in self.servers:
                status, _ = self._inspect_replica(server, target, fid, meta.get("checksum"))
                distribution[server] = status
            rows.append({
                "file_id": fid,
                "file_name": meta.get("file_name"),
                "owner": target,
                "permission": meta.get("permission"),
                "size": meta.get("size", 0),
                "distribution": distribution,
            })
        log_operation(user, "LIST_FILES", target, "SUCCESS", detail=f"count={len(rows)}")
        return rows

    # ------------------------------------------------------------------
    # Integrity, status and administration
    # ------------------------------------------------------------------
    def integrity_check(self):
        """Verify every file's replicas, repairing damaged copies when possible."""
        reports = []
        with self._guard("index"):
            index = self._load_index()
            changed = False
            for fid in sorted(index):
                meta = index[fid]
                good, statuses, repaired = self._sync_replicas(fid, meta)
                if good is None:
                    action = "no healthy copy available"
                elif repaired:
                    action = "recovered from healthy copy: " + ", ".join(repaired)
                    log_operation(None, "RECOVERY", fid, "RECOVERED", detail=action)
                else:
                    action = "none"
                consistent = good is not None and all(
                    st in ("OK", "RECOVERED") for st in statuses.values())
                if good is not None:
                    healthy = [s for s, st in statuses.items()
                               if st in ("OK", "RECOVERED")]
                    if meta.get("replicas") != healthy:
                        meta["replicas"] = healthy
                        changed = True
                reports.append({
                    "file_id": fid,
                    "replicas": statuses,
                    "consistent": consistent,
                    "action": action,
                })
                log_operation(None, "INTEGRITY_CHECK", fid,
                              "CONSISTENT" if consistent else "INCONSISTENT",
                              detail=action)
            if changed:
                self._save_index(index)
        return reports

    def system_status(self):
        """Return a dictionary describing clients, servers and file distribution."""
        sessions = self._prune_sessions(self._load_sessions())
        active = sorted(
            ({"client_id": info.get("client_id"),
              "username": info.get("username"),
              "pid": info.get("pid")}
             for info in sessions.values() if info.get("status") == "online"),
            key=lambda item: item["client_id"] or 0)
        servers = {s: ("ONLINE" if self._server_available(s) else "OFFLINE")
                   for s in self.servers}
        index = self._load_index()
        files = [{"file_id": fid,
                  "owner": meta.get("owner"),
                  "permission": meta.get("permission"),
                  "replicas": meta.get("replicas", [])}
                 for fid, meta in sorted(index.items())]
        return {
            "max_clients": self.max_clients,
            "active_clients": active,
            "storage_servers": servers,
            "files": files,
            "file_count": len(files),
        }

    def init_system(self):
        """Create the directory structure and default configuration files."""
        paths.ensure_base_dirs()
        if not os.path.isfile(paths.SYSTEM_CONFIG_FILE):
            _write_json(paths.SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
        if not os.path.isfile(paths.USERS_FILE):
            _write_json(paths.USERS_FILE, DEFAULT_USERS)
        if not os.path.isfile(paths.METADATA_FILE):
            self._save_index({})
        log_operation(None, "INIT_SYSTEM", None, "SUCCESS")

    def cleanup_system(self):
        """Delete all user data (servers/, clients/, logs/ contents).

        The config/ directory is preserved.
        """
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                full = os.path.join(directory, entry)
                if os.path.isdir(full) and not os.path.islink(full):
                    shutil.rmtree(full, ignore_errors=True)
                else:
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        paths.ensure_base_dirs()
        self._save_index({})
        log_operation(None, "CLEANUP", None, "SUCCESS")
