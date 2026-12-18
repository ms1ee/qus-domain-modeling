"""Proxy server: authentication, sessions, permissions, concurrency control and replication."""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs.config import (
    ensure_config_files,
    hash_password,
    load_permissions,
    load_system_config,
    load_users,
    normalize_permission,
    save_permissions,
)
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, TEMP_DIR, ensure_base_dirs
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster
from distributed_fs.utils import (
    FSError,
    new_id,
    now_str,
    read_json,
    sha256_bytes,
    validate_name,
    write_json,
)

METADATA_FILE = os.path.join(SERVERS_DIR, "metadata.json")
META_LOCK_FILE = os.path.join(TEMP_DIR, "meta.lock")
QUEUE_HISTORY = 100


def is_allowed(user, owner, level, operation):
    """Access rules: owner and 'full' (shared) allow everything; 'writable' allows
    read/write but not delete; 'readonly' allows read; 'private' allows only the owner."""
    if user == owner or level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_config_files()
        self.system_config = load_system_config()
        ensure_base_dirs(self.system_config["storage_servers"])
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config)

    # ------------------------------------------------------------------ helpers

    @contextmanager
    def _meta_lock(self):
        lock = FileLock(META_LOCK_FILE, self.timeout)
        if not lock.acquire(wait=5.0):
            raise FSError("System is busy. Please retry later.")
        try:
            yield
        finally:
            lock.release()

    @contextmanager
    def _file_operation(self, ident, session, operation):
        """Exclusive per-file write lock (non-blocking) plus an operation queue record."""
        lock = FileLock(os.path.join(TEMP_DIR, ident + ".lock"), self.timeout)
        if not lock.acquire(wait=0.0):
            raise FSError("File is being written by another process. Please retry later.")
        entry_id = None
        status = "failed"
        try:
            entry_id = self._queue_add(ident, session, operation)
            yield
            status = "done"
        finally:
            if entry_id is not None:
                self._queue_update(ident, entry_id, status)
            lock.release()

    def _queue_path(self, ident):
        return os.path.join(TEMP_DIR, "queue_%s.json" % ident)

    def _read_queue(self, ident):
        data = read_json(self._queue_path(ident), {})
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            data = {"file": ident, "entries": []}
        return data

    def _queue_add(self, ident, session, operation):
        data = self._read_queue(ident)
        entry = {
            "entry_id": new_id(),
            "client_id": session.get("client_id"),
            "user": session.get("username"),
            "operation": operation,
            "request_time": now_str(),
            "timestamp": time.time(),
            "status": "running",
        }
        data["entries"] = (data["entries"] + [entry])[-QUEUE_HISTORY:]
        write_json(self._queue_path(ident), data)
        return entry["entry_id"]

    def _queue_update(self, ident, entry_id, status):
        data = self._read_queue(ident)
        for entry in data["entries"]:
            if entry.get("entry_id") == entry_id:
                entry["status"] = status
        write_json(self._queue_path(ident), data)

    def _try_repair(self, owner, ident, expected):
        """Replica recovery; skipped when a write to the file is in progress."""
        lock = FileLock(os.path.join(TEMP_DIR, ident + ".lock"), self.timeout)
        if not lock.acquire(wait=0.0):
            return []
        try:
            recovered = self.storage.repair(owner, ident, expected)
        finally:
            lock.release()
        if recovered:
            log_event("system", "RECOVER_REPLICA", ident, "SUCCESS", "servers=%s" % ",".join(recovered))
        return recovered

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Please login first.")
        return session

    def _load_meta(self):
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_meta(self, meta):
        write_json(METADATA_FILE, meta)

    def _get_level(self, ident):
        return load_permissions().get(ident, "private")

    def _all_owners(self, meta):
        owners = set(self.storage.find_owners())
        for info in meta.values():
            if isinstance(info, dict) and info.get("owner"):
                owners.add(info["owner"])
        return sorted(owners)

    def _resolve(self, user, name):
        """Own file first, otherwise another user's file with the same name."""
        meta = self._load_meta()
        owners = [user] + [o for o in self._all_owners(meta) if o != user]
        for owner in owners:
            ident = "%s_%s" % (owner, name)
            if ident in meta or self.storage.locate(owner, ident):
                return owner, ident
        return None

    def _find_or_fail(self, user, name):
        found = self._resolve(user, name)
        if found is None:
            raise FSError("File not found.")
        return found

    def _check_permission(self, user, owner, ident, operation):
        level = self._get_level(ident)
        allowed = is_allowed(user, owner, level, operation)
        log_event(
            user,
            "PERMISSION_CHECK",
            ident,
            "GRANTED" if allowed else "DENIED",
            "operation=%s permission_level=%s" % (operation, level),
        )
        if not allowed:
            raise FSError("Permission denied.")
        return level

    @staticmethod
    def _consistency(states):
        values = list(states.values())
        if values and all(v == "OK" for v in values):
            return "CONSISTENT"
        if "OK" not in values:
            return "LOST"
        if "CORRUPT" in values:
            return "CORRUPTED"
        return "DEGRADED"

    @staticmethod
    def _disk_usage():
        total = 0
        for root, _dirs, files in os.walk(SERVERS_DIR):
            for name in files:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                except OSError:
                    pass
        return total

    # ------------------------------------------------------------ session api

    def login(self, username, password, client_id=None):
        users = load_users()
        if username not in users or not isinstance(users[username], dict):
            log_event(username, "LOGIN_FAILURE", None, "FAILED", "unknown user")
            raise FSError("Invalid username.")
        if users[username].get("password_hash") != hash_password(password):
            log_event(username, "LOGIN_FAILURE", None, "FAILED", "wrong password")
            raise FSError("Invalid password.")
        session_id = self.sessions.create(username, client_id or "client_%d" % os.getpid())
        log_event(username, "LOGIN_SUCCESS", None, "SUCCESS", "session=%s" % session_id[:8])
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_event(session["username"], "LOGOUT", None, "SUCCESS", "session=%s" % session_id[:8])
        return True

    # -------------------------------------------------------------- file api

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)
        owner, ident = self._find_or_fail(user, file_name)
        level = self._check_permission(user, owner, ident, "read")
        expected = self._load_meta().get(ident, {}).get("sha256")
        self._try_repair(owner, ident, expected)
        data = self.storage.read_valid(owner, ident, expected)
        if data is None and self.storage.locate(owner, ident):
            data = self.storage.read_valid(owner, ident, None)
        if data is None:
            raise FSError("File data is unavailable on all storage servers.")
        log_event(user, "READ_FILE", ident, "SUCCESS", "permission=%s" % level)
        return data.decode("utf-8", errors="replace")

    def create_file(self, session_id, file_name, permission="private"):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)
        level = normalize_permission(permission)
        ident = "%s_%s" % (user, file_name)
        with self._file_operation(ident, session, "create"):
            with self._meta_lock():
                meta = self._load_meta()
                if ident in meta or self.storage.locate(user, ident):
                    raise FSError("File already exists.")
                if not self.storage.write_replicas(user, ident, b""):
                    raise FSError("No storage server is available.")
                stamp = now_str()
                meta[ident] = {
                    "owner": user,
                    "name": file_name,
                    "size": 0,
                    "sha256": sha256_bytes(b""),
                    "created": stamp,
                    "modified": stamp,
                }
                self._save_meta(meta)
                perms = load_permissions()
                perms[ident] = level
                save_permissions(perms)
        log_event(user, "CREATE_FILE", ident, "SUCCESS", "permission=%s" % level)
        return "File created successfully."

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        owner, ident = self._find_or_fail(user, file_name)
        self._check_permission(user, owner, ident, "write")
        with self._file_operation(ident, session, "write"):
            if not self.storage.write_replicas(owner, ident, data):
                raise FSError("No storage server is available.")
            with self._meta_lock():
                meta = self._load_meta()
                info = meta.get(ident) if isinstance(meta.get(ident), dict) else {}
                stamp = now_str()
                info.update({
                    "owner": owner,
                    "name": file_name,
                    "size": len(data),
                    "sha256": sha256_bytes(data),
                    "modified": stamp,
                })
                info.setdefault("created", stamp)
                meta[ident] = info
                self._save_meta(meta)
        log_event(user, "WRITE_FILE", ident, "SUCCESS", "size=%d" % len(data))
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)
        owner, ident = self._find_or_fail(user, file_name)
        self._check_permission(user, owner, ident, "delete")
        with self._file_operation(ident, session, "delete"):
            self.storage.remove_replicas(owner, ident)
            with self._meta_lock():
                meta = self._load_meta()
                meta.pop(ident, None)
                self._save_meta(meta)
                perms = load_permissions()
                perms.pop(ident, None)
                save_permissions(perms)
        log_event(user, "DELETE_FILE", ident, "SUCCESS", None)
        return "File deleted successfully."

    def search(self, session_id, keyword):
        user = self._session(session_id)["username"]
        keyword_lower = str(keyword).lower()
        meta = self._load_meta()
        results = []
        for owner in self._all_owners(meta):
            for ident in self.storage.list_idents(owner):
                name = ident[len(owner) + 1:]
                if keyword_lower not in name.lower():
                    continue
                level = self._get_level(ident)
                if not is_allowed(user, owner, level, "read"):
                    continue
                results.append({
                    "owner": owner,
                    "name": name,
                    "permission": level,
                    "locations": self.storage.locate(owner, ident),
                })
        log_event(user, "SEARCH_FILE", keyword, "SUCCESS", "matches=%d" % len(results))
        return results

    def list_files(self, session_id):
        user = self._session(session_id)["username"]
        meta = self._load_meta()
        perms = load_permissions()
        expected = len(self.storage.server_names)
        rows = []
        for ident in self.storage.list_idents(user):
            info = meta.get(ident) if isinstance(meta.get(ident), dict) else {}
            rows.append({
                "name": ident[len(user) + 1:],
                "owner": user,
                "permission": perms.get(ident, "private"),
                "size": info.get("size", 0),
                "locations": self.storage.locate(user, ident),
                "expected": expected,
            })
        log_event(user, "LIST_FILES", None, "SUCCESS", "files=%d" % len(rows))
        return rows

    # --------------------------------------------------------- system api

    def integrity(self):
        meta = self._load_meta()
        owners = {}
        for owner in self._all_owners(meta):
            for ident in self.storage.list_idents(owner):
                owners[ident] = owner
        for ident, info in meta.items():
            if isinstance(info, dict) and info.get("owner"):
                owners.setdefault(ident, info["owner"])
        report = []
        for ident in sorted(owners):
            owner = owners[ident]
            info = meta.get(ident) if isinstance(meta.get(ident), dict) else {}
            expected = info.get("sha256")
            states = self.storage.replica_states(owner, ident, expected)
            recovered = []
            if "OK" in states.values() and any(v != "OK" for v in states.values()):
                recovered = self._try_repair(owner, ident, expected)
                if recovered:
                    states = self.storage.replica_states(owner, ident, expected)
            report.append({
                "owner": owner,
                "name": ident[len(owner) + 1:],
                "ident": ident,
                "replicas": states,
                "status": self._consistency(states),
                "recovered": recovered,
            })
        log_event("system", "INTEGRITY_CHECK", None, "SUCCESS", "files=%d" % len(report))
        return report

    def status(self):
        active = self.sessions.list_active()
        servers = []
        for name in self.storage.server_names:
            online = self.storage.is_online(name)
            servers.append({
                "name": name,
                "status": "ONLINE" if online else "OFFLINE",
                "files": self.storage.count_files(name) if online else 0,
            })
        return {
            "active_count": len(active),
            "active_users": sorted(s.get("username", "") for s in active),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "disk_usage": self._disk_usage(),
        }

    def get_config(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_capacity": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.system_config["operation_timeout"]),
        }

    def init_system(self):
        ensure_base_dirs(self.system_config["storage_servers"])
        ensure_config_files()
        log_event("system", "INIT_SYSTEM", None, "SUCCESS", None)
        return "System initialized."

    def cleanup(self):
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
        ensure_base_dirs(self.system_config["storage_servers"])
        log_event("system", "CLEANUP", None, "SUCCESS", "user data removed")
        return "System cleaned up."
