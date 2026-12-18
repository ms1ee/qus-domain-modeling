"""Proxy server: session management, access control, replication and recovery."""
import os
import re
import shutil
import time
import uuid
from contextlib import contextmanager

from distributed_fs import paths
from distributed_fs.config import (
    PERMISSION_LEVELS,
    ensure_layout,
    load_system_config,
    load_users,
    read_json,
    write_json,
)
from distributed_fs.errors import FSError, LockBusyError
from distributed_fs.locks import ResourceLock, safe_name
from distributed_fs.logger import log_operation
from distributed_fs.storage import StorageServer, checksum

BUSY_MESSAGE = "File is being written by another process, please retry later."
NAME_PATTERN = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._\-]*$")
MAX_NAME_LENGTH = 100
QUEUE_HISTORY_LIMIT = 50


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


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        target = os.path.join(directory, name)
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target)
            else:
                os.remove(target)
        except OSError:
            pass


class Proxy:
    """Central coordinator between clients and storage servers."""

    def __init__(self):
        ensure_layout()
        cfg = load_system_config()
        storage_servers = [str(name) for name in cfg.get("storage_servers", [])]
        self.system_config = {
            "cache_size": int(cfg.get("cache_capacity", 5)),
            "max_clients": int(cfg.get("max_clients", 3)),
            "operation_timeout": float(cfg.get("operation_timeout", 30)),
            "storage_servers": storage_servers,
            "max_file_size": int(cfg.get("max_file_size", 500 * 1024)),
        }
        self.servers = [StorageServer(name) for name in storage_servers]
        self.timeout = self.system_config["operation_timeout"]

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def _load_sessions(self):
        data = read_json(paths.SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_sessions(self, sessions):
        write_json(paths.SESSIONS_FILE, sessions)

    @staticmethod
    def _live_sessions(sessions):
        return {
            sid: s
            for sid, s in sessions.items()
            if isinstance(s, dict)
            and s.get("login_status") == "online"
            and _pid_alive(s.get("pid"))
        }

    def _session_user(self, session_id):
        if not session_id:
            raise FSError("Not logged in. Please login first.")
        session = self._load_sessions().get(session_id)
        if not isinstance(session, dict) or session.get("login_status") != "online":
            raise FSError("Session is no longer valid. Please login again.")
        return session["username"]

    def login(self, username, password, client_id=None):
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        with ResourceLock("sessions", self.timeout):
            sessions = self._live_sessions(self._load_sessions())
            if len(sessions) >= self.system_config["max_clients"]:
                log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "maximum clients reached")
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id or f"client_{os.getpid()}",
                "username": username,
                "login_status": "online",
                "pid": os.getpid(),
                "login_time": time.time(),
            }
            self._save_sessions(sessions)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        with ResourceLock("sessions", self.timeout):
            sessions = self._load_sessions()
            session = sessions.pop(session_id, None)
            if session is None:
                raise FSError("Not logged in.")
            self._save_sessions(sessions)
        username = session.get("username") if isinstance(session, dict) else None
        log_operation(username, "LOGOUT", "-", "SUCCESS", f"session={session_id}")

    def active_session_count(self):
        return len(self._live_sessions(self._load_sessions()))

    # ------------------------------------------------------------------
    # Metadata, permissions and queue helpers
    # ------------------------------------------------------------------
    def _load_metadata(self):
        data = read_json(paths.METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_metadata(self, meta):
        write_json(paths.METADATA_FILE, meta)

    def _load_permissions(self):
        data = read_json(paths.PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_permissions(self, perms):
        write_json(paths.PERMISSIONS_FILE, perms)

    @staticmethod
    def _queue_path(key):
        return os.path.join(paths.TEMP_DIR, "queue_" + safe_name(key))

    def _enqueue(self, key, user, operation):
        path = self._queue_path(key)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entry = {
            "id": uuid.uuid4().hex,
            "client_id": f"client_{os.getpid()}",
            "user": user,
            "timestamp": time.time(),
            "operation": operation,
            "status": "pending",
        }
        entries.append(entry)
        write_json(path, entries[-QUEUE_HISTORY_LIMIT:])
        return entry["id"]

    def _complete(self, key, entry_id):
        path = self._queue_path(key)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            return
        for entry in entries:
            if isinstance(entry, dict) and entry.get("id") == entry_id:
                entry["status"] = "done"
                entry["completed_at"] = time.time()
        write_json(path, entries[-QUEUE_HISTORY_LIMIT:])

    @contextmanager
    def _file_lock(self, key):
        lock = ResourceLock(f"file_{key}", self.timeout, wait=False)
        try:
            lock.acquire()
        except LockBusyError:
            raise FSError(BUSY_MESSAGE) from None
        try:
            yield
        finally:
            lock.release()

    @staticmethod
    def _validate_name(file_name):
        if (
            not file_name
            or len(file_name) > MAX_NAME_LENGTH
            or not NAME_PATTERN.match(file_name)
        ):
            raise FSError("Invalid file name.")

    def _resolve(self, user, file_name):
        """Find the user's own file, or else another user's file with that name."""
        meta = self._load_metadata()
        key = f"{user}_{file_name}"
        if key in meta:
            return key, meta[key]
        candidates = sorted(
            k for k, entry in meta.items()
            if isinstance(entry, dict) and entry.get("file_name") == file_name
        )
        if candidates:
            return candidates[0], meta[candidates[0]]
        raise FSError("File not found.")

    def _permission_of(self, key):
        return self._load_permissions().get(key, "private")

    def _check_access(self, user, key, owner, op):
        level = self._permission_of(key)
        if user == owner:
            allowed = True
        elif level == "full":
            allowed = True
        elif level == "writable":
            allowed = op in ("read", "write")
        elif level == "readonly":
            allowed = op == "read"
        else:
            allowed = False
        log_operation(
            user,
            "PERMISSION_CHECK",
            key,
            "ALLOWED" if allowed else "DENIED",
            f"op={op} permission={level} verification={'PASS' if allowed else 'FAIL'}",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _new_entry(self, owner, file_name, data, now):
        return {
            "owner": owner,
            "file_name": file_name,
            "created": now,
            "modified": now,
            "size": len(data),
            "checksum": checksum(data),
            "replicas": [srv.server_id for srv in self.servers],
        }

    def _write_replicas(self, owner, key, data):
        written = []
        for srv in self.servers:
            try:
                srv.write_replica(owner, key, data)
            except OSError:
                continue
            written.append(srv.server_id)
        if not written:
            raise FSError("Write failed: no storage server is available.")
        return written

    def _try_repair(self, key, entry, good, bad):
        """Restore bad replicas from good data. Skipped if the file is busy."""
        lock = ResourceLock(f"file_{key}", self.timeout, wait=False)
        try:
            lock.acquire()
        except LockBusyError:
            return False
        try:
            start = time.time()
            repaired = []
            for srv in bad:
                try:
                    srv.write_replica(entry["owner"], key, good)
                except OSError:
                    continue
                repaired.append(srv.server_id)
            if repaired:
                log_operation(
                    entry["owner"],
                    "RECOVER_REPLICA",
                    key,
                    "SUCCESS",
                    f"servers={','.join(repaired)} elapsed={time.time() - start:.3f}s",
                )
            return bool(repaired)
        finally:
            lock.release()

    def _read_verified(self, key, entry):
        owner = entry["owner"]
        expected = entry.get("checksum")
        good = None
        bad = []
        for srv in self.servers:
            data = srv.read_replica(owner, key)
            if data is not None and checksum(data) == expected:
                if good is None:
                    good = data
            else:
                bad.append(srv)
        if good is None:
            raise FSError("File data is unavailable on all storage servers.")
        if bad:
            self._try_repair(key, entry, good, bad)
        return good

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        user = self._session_user(session_id)
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        key = f"{user}_{file_name}"
        with self._file_lock(key):
            qid = self._enqueue(key, user, "CREATE_FILE")
            try:
                with ResourceLock("metadata", self.timeout):
                    meta = self._load_metadata()
                    if key in meta:
                        raise FSError("File already exists.")
                    now = time.time()
                    self._write_replicas(user, key, b"")
                    meta[key] = self._new_entry(user, file_name, b"", now)
                    self._save_metadata(meta)
                    perms = self._load_permissions()
                    perms[key] = permission
                    self._save_permissions(perms)
            finally:
                self._complete(key, qid)
        log_operation(user, "CREATE_FILE", key, "SUCCESS", f"permission={permission}")

    def read_file(self, session_id, file_name):
        user = self._session_user(session_id)
        key, entry = self._resolve(user, file_name)
        self._check_access(user, key, entry["owner"], "read")
        data = self._read_verified(key, entry)
        log_operation(user, "READ_FILE", key, "SUCCESS", f"size={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        user = self._session_user(session_id)
        data = content.encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise FSError("File exceeds the maximum size of 500KB.")
        key, entry = self._resolve(user, file_name)
        self._check_access(user, key, entry["owner"], "write")
        owner = entry["owner"]
        with self._file_lock(key):
            if key not in self._load_metadata():
                raise FSError("File not found.")
            qid = self._enqueue(key, user, "WRITE_FILE")
            try:
                self._write_replicas(owner, key, data)
                with ResourceLock("metadata", self.timeout):
                    meta = self._load_metadata()
                    current = meta.get(key)
                    if isinstance(current, dict):
                        current["size"] = len(data)
                        current["checksum"] = checksum(data)
                        current["modified"] = time.time()
                        self._save_metadata(meta)
            finally:
                self._complete(key, qid)
        log_operation(user, "WRITE_FILE", key, "SUCCESS", f"size={len(data)}")

    def delete_file(self, session_id, file_name):
        user = self._session_user(session_id)
        key, entry = self._resolve(user, file_name)
        self._check_access(user, key, entry["owner"], "delete")
        owner = entry["owner"]
        with self._file_lock(key):
            if key not in self._load_metadata():
                raise FSError("File not found.")
            qid = self._enqueue(key, user, "DELETE_FILE")
            try:
                for srv in self.servers:
                    srv.delete_replica(owner, key)
                with ResourceLock("metadata", self.timeout):
                    meta = self._load_metadata()
                    meta.pop(key, None)
                    self._save_metadata(meta)
                    perms = self._load_permissions()
                    perms.pop(key, None)
                    self._save_permissions(perms)
            finally:
                self._complete(key, qid)
        log_operation(user, "DELETE_FILE", key, "SUCCESS", "")

    def file_version(self, session_id, file_name):
        """Return the current content checksum of the accessible file, or None."""
        try:
            user = self._session_user(session_id)
            key, entry = self._resolve(user, file_name)
            self._check_access(user, key, entry["owner"], "read")
        except FSError:
            return None
        return entry.get("checksum")

    def search_files(self, session_id, keyword):
        self._session_user(session_id)
        perms = self._load_permissions()
        results = {}
        needle = keyword.lower()
        for srv in self.servers:
            for owner, key in srv.list_replicas():
                base = key[len(owner) + 1:] if key.startswith(owner + "_") else key
                if needle not in base.lower():
                    continue
                record = results.setdefault(key, {
                    "name": base,
                    "key": key,
                    "owner": owner,
                    "permission": perms.get(key, "private"),
                    "locations": [],
                })
                record["locations"].append(srv.server_id)
        return sorted(results.values(), key=lambda item: item["key"])

    def list_files(self, session_id, owner):
        self._session_user(session_id)
        meta = self._load_metadata()
        perms = self._load_permissions()
        result = []
        for key, entry in sorted(meta.items()):
            if not isinstance(entry, dict) or entry.get("owner") != owner:
                continue
            locations = [srv.server_id for srv in self.servers if srv.has_replica(owner, key)]
            result.append({
                "name": entry.get("file_name", key),
                "key": key,
                "owner": owner,
                "permission": perms.get(key, "private"),
                "size": entry.get("size", 0),
                "locations": locations,
                "distribution": "COMPLETE" if len(locations) == len(self.servers) else "DEGRADED",
            })
        return result

    # ------------------------------------------------------------------
    # Maintenance
    # ------------------------------------------------------------------
    def integrity_check(self):
        meta = self._load_metadata()
        report = []
        for key, entry in sorted(meta.items()):
            if not isinstance(entry, dict):
                continue
            owner = entry.get("owner", "")
            expected = entry.get("checksum")
            states = {}
            good = None
            bad = []
            for srv in self.servers:
                data = srv.read_replica(owner, key)
                if data is None:
                    states[srv.server_id] = "MISSING"
                    bad.append(srv)
                elif checksum(data) != expected:
                    states[srv.server_id] = "CORRUPT"
                    bad.append(srv)
                else:
                    states[srv.server_id] = "OK"
                    if good is None:
                        good = data
            if not bad:
                status = "CONSISTENT"
            elif good is None:
                status = "LOST"
            elif self._try_repair(key, entry, good, bad):
                status = "RECOVERED"
                for srv in bad:
                    states[srv.server_id] = "RESTORED"
            else:
                status = "DEGRADED"
            report.append({"file": key, "owner": owner, "replicas": states, "status": status})
        return report

    def status(self):
        sessions = self._live_sessions(self._load_sessions())
        meta = self._load_metadata()
        perms = self._load_permissions()
        servers = []
        for srv in self.servers:
            servers.append({
                "id": srv.server_id,
                "status": srv.health_status(),
                "files": len(srv.list_replicas()),
            })
        files = []
        for key, entry in sorted(meta.items()):
            if not isinstance(entry, dict):
                continue
            owner = entry.get("owner", "")
            locations = [srv.server_id for srv in self.servers if srv.has_replica(owner, key)]
            files.append({
                "key": key,
                "name": entry.get("file_name", key),
                "owner": owner,
                "permission": perms.get(key, "private"),
                "locations": locations,
            })
        return {
            "active_sessions": len(sessions),
            "max_clients": self.system_config["max_clients"],
            "servers": servers,
            "files": files,
        }

    def cleanup(self):
        with ResourceLock("sessions", self.timeout):
            self._save_sessions({})
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(directory)
        ensure_layout()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
