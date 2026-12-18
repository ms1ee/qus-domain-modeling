"""Proxy server: sessions, access control, replication and file operations."""

import os
import re
import shutil
import time
import uuid
from contextlib import contextmanager

from distributed_fs.config_store import (
    ensure_default_configs,
    load_system_config,
    load_users,
)
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_event
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    METADATA_FILE,
    METADATA_LOCK,
    SERVERS_DIR,
    SESSIONS_FILE,
    SESSIONS_LOCK,
    ensure_base_dirs,
    file_lock_path,
    queue_file_path,
)
from distributed_fs.permissions import (
    can_access,
    check_permission,
    normalize_permission,
)
from distributed_fs.storage import ReplicaStore, checksum

MAX_FILE_BYTES = 500 * 1024
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
FILE_BUSY_MESSAGE = "File is being written by another process, please retry later."
SYSTEM_BUSY_MESSAGE = "System is busy, please retry later."


class ProxyError(Exception):
    """Error that is reported to the user."""


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def make_file_id(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def validate_file_name(file_name):
    if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
        raise ProxyError("Invalid file name.")
    if file_name.endswith("."):
        raise ProxyError("Invalid file name.")


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.users = load_users()
        self.servers = list(self.system_config["storage_servers"])
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config.get("operation_timeout", 60))
        self.max_file_bytes = int(self.system_config.get("max_file_size", MAX_FILE_BYTES))
        self.store = ReplicaStore(self.servers)

    # ------------------------------------------------------------------
    # Locking helpers
    # ------------------------------------------------------------------
    @contextmanager
    def _locked(self, path, timeout, busy_message):
        lock = FileLock(path, timeout=timeout, stale_after=self.operation_timeout)
        if not lock.acquire():
            raise ProxyError(busy_message)
        try:
            yield
        finally:
            lock.release()

    def _session_lock(self):
        return self._locked(SESSIONS_LOCK, 5.0, SYSTEM_BUSY_MESSAGE)

    def _metadata_lock(self):
        return self._locked(METADATA_LOCK, 5.0, SYSTEM_BUSY_MESSAGE)

    def _file_lock(self, file_id):
        return self._locked(file_lock_path(file_id), 0.0, FILE_BUSY_MESSAGE)

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def _load_sessions(self):
        sessions = read_json(SESSIONS_FILE, {})
        if not isinstance(sessions, dict):
            return {}
        return {
            sid: info
            for sid, info in sessions.items()
            if isinstance(info, dict) and _pid_alive(info.get("pid"))
        }

    def _get_session(self, session_id):
        if not session_id:
            raise ProxyError("Please login first.")
        sessions = read_json(SESSIONS_FILE, {})
        info = sessions.get(session_id) if isinstance(sessions, dict) else None
        if not info:
            raise ProxyError("Session is invalid. Please login again.")
        return info

    def login(self, client_id, username, password):
        if username not in self.users or self.users[username] != password:
            log_event(username or "-", "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise ProxyError("Invalid username or password.")
        with self._session_lock():
            sessions = self._load_sessions()
            if len(sessions) >= self.max_clients:
                log_event(username, "LOGIN_FAILED", "-", "FAILED", "maximum clients reached")
                raise ProxyError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": _now(),
            }
            write_json(SESSIONS_FILE, sessions)
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        info = self._get_session(session_id)
        with self._session_lock():
            sessions = self._load_sessions()
            sessions.pop(session_id, None)
            write_json(SESSIONS_FILE, sessions)
        log_event(info["username"], "LOGOUT", "-", "SUCCESS", f"client={info.get('client_id')}")

    # ------------------------------------------------------------------
    # Metadata helpers
    # ------------------------------------------------------------------
    def _read_metadata(self):
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def _write_metadata(self, metadata):
        write_json(METADATA_FILE, metadata)

    def _find_file(self, username, file_name):
        metadata = self._read_metadata()
        own_id = make_file_id(username, file_name)
        if own_id in metadata:
            return own_id, metadata[own_id]
        for file_id in sorted(metadata):
            if metadata[file_id]["name"] == file_name:
                return file_id, metadata[file_id]
        return None

    def _check_access(self, username, file_id, meta, operation):
        if not check_permission(username, meta["owner"], file_id, meta["permission"], operation):
            raise ProxyError("Permission denied.")

    def _append_queue(self, file_id, client_id, operation, status):
        path = queue_file_path(file_id)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append({
            "client_id": client_id,
            "timestamp": _now(),
            "operation": operation,
            "status": status,
        })
        write_json(path, entries[-100:])

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission="writable"):
        info = self._get_session(session_id)
        user = info["username"]
        validate_file_name(file_name)
        level = normalize_permission(permission)
        if level is None:
            raise ProxyError("Invalid permission. Use writable, readonly, or private.")
        file_id = make_file_id(user, file_name)
        with self._file_lock(file_id):
            with self._metadata_lock():
                metadata = self._read_metadata()
                if file_id in metadata:
                    raise ProxyError("File already exists.")
                written = self.store.write_replicas(user, file_id, b"")
                if not written:
                    raise ProxyError("No storage server is available.")
                metadata[file_id] = {
                    "name": file_name,
                    "owner": user,
                    "permission": level,
                    "created": _now(),
                    "modified": _now(),
                    "size": 0,
                    "checksum": checksum(b""),
                    "replicas": written,
                }
                self._write_metadata(metadata)
            self._append_queue(file_id, info.get("client_id"), "CREATE_FILE", "SUCCESS")
        log_event(user, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")
        return file_id

    def read_file(self, session_id, file_name):
        info = self._get_session(session_id)
        user = info["username"]
        validate_file_name(file_name)
        found = self._find_file(user, file_name)
        if found is None:
            raise ProxyError("File not found.")
        file_id, meta = found
        self._check_access(user, file_id, meta, "read")
        data = self._read_with_recovery(file_id, meta)
        log_event(user, "READ_FILE", file_id, "SUCCESS", f"client={info.get('client_id')}")
        return data.decode("utf-8", errors="replace")

    def _read_with_recovery(self, file_id, meta):
        expected = meta["checksum"]
        good = None
        valid = []
        bad = []
        for server in self.servers:
            data = self.store.read_replica(server, meta["owner"], file_id)
            if data is not None and checksum(data) == expected:
                valid.append(server)
                if good is None:
                    good = data
            else:
                bad.append(server)
        if good is None:
            log_event("system", "READ_FILE", file_id, "FAILED", "no valid replica")
            raise ProxyError("No available replica for file.")
        if bad:
            self._recover_replicas(file_id, meta, good, bad, valid)
        return good

    def _recover_replicas(self, file_id, meta, data, targets, valid):
        recovered = [s for s in targets if self.store.write_replica(s, meta["owner"], file_id, data)]
        if not recovered:
            return []
        try:
            with self._metadata_lock():
                metadata = self._read_metadata()
                if file_id in metadata:
                    keep = set(valid) | set(recovered)
                    metadata[file_id]["replicas"] = [s for s in self.servers if s in keep]
                    self._write_metadata(metadata)
        except ProxyError:
            pass
        log_event("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                  f"servers={','.join(recovered)}")
        return recovered

    def write_file(self, session_id, file_name, content):
        info = self._get_session(session_id)
        user = info["username"]
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_bytes:
            raise ProxyError("File exceeds the maximum size of 500KB.")
        found = self._find_file(user, file_name)
        if found is None:
            raise ProxyError("File not found.")
        file_id, meta = found
        self._check_access(user, file_id, meta, "write")
        with self._file_lock(file_id):
            with self._metadata_lock():
                metadata = self._read_metadata()
                meta = metadata.get(file_id)
                if meta is None:
                    raise ProxyError("File not found.")
                written = self.store.write_replicas(meta["owner"], file_id, data)
                if not written:
                    raise ProxyError("No storage server is available.")
                meta["size"] = len(data)
                meta["checksum"] = checksum(data)
                meta["modified"] = _now()
                meta["replicas"] = written
                self._write_metadata(metadata)
            self._append_queue(file_id, info.get("client_id"), "WRITE_FILE", "SUCCESS")
        log_event(user, "WRITE_FILE", file_id, "SUCCESS",
                  f"client={info.get('client_id')}; size={len(data)}")
        return file_id

    def delete_file(self, session_id, file_name):
        info = self._get_session(session_id)
        user = info["username"]
        validate_file_name(file_name)
        found = self._find_file(user, file_name)
        if found is None:
            raise ProxyError("File not found.")
        file_id, meta = found
        self._check_access(user, file_id, meta, "delete")
        with self._file_lock(file_id):
            with self._metadata_lock():
                metadata = self._read_metadata()
                removed = metadata.pop(file_id, None)
                if removed is None:
                    raise ProxyError("File not found.")
                self._write_metadata(metadata)
            self.store.delete_replicas(removed["owner"], file_id)
            self._append_queue(file_id, info.get("client_id"), "DELETE_FILE", "SUCCESS")
        log_event(user, "DELETE_FILE", file_id, "SUCCESS", f"client={info.get('client_id')}")
        return file_id

    def search_files(self, session_id, keyword):
        info = self._get_session(session_id)
        user = info["username"]
        needle = str(keyword).lower()
        metadata = self._read_metadata()
        locations = self.store.scan_locations()
        results = []
        for file_id in sorted(locations):
            meta = metadata.get(file_id)
            if meta is None or needle not in meta["name"].lower():
                continue
            if not can_access(user, meta["owner"], meta["permission"], "read"):
                continue
            results.append({
                "file": file_id,
                "name": meta["name"],
                "owner": meta["owner"],
                "locations": locations[file_id],
            })
        log_event(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        info = self._get_session(session_id)
        user = info["username"]
        target = owner or user
        metadata = self._read_metadata()
        locations = self.store.scan_locations()
        results = []
        for file_id in sorted(metadata):
            meta = metadata[file_id]
            if meta["owner"] != target:
                continue
            if target != user and not can_access(user, meta["owner"], meta["permission"], "read"):
                continue
            present = locations.get(file_id, [])
            results.append({
                "file": file_id,
                "name": meta["name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "size": meta.get("size", 0),
                "locations": present,
                "status": "complete" if len(present) == len(self.servers) else "degraded",
            })
        return results

    def integrity_check(self, session_id):
        info = self._get_session(session_id)
        user = info["username"]
        metadata = self._read_metadata()
        results = []
        for file_id in sorted(metadata):
            meta = metadata[file_id]
            states = {}
            valid = []
            good = None
            for server in self.servers:
                if not self.store.is_available(server):
                    states[server] = "server unavailable"
                    continue
                data = self.store.read_replica(server, meta["owner"], file_id)
                if data is None:
                    states[server] = "missing"
                    continue
                if checksum(data) != meta["checksum"]:
                    states[server] = "corrupted"
                    continue
                states[server] = "ok"
                valid.append(server)
                if good is None:
                    good = data
            consistent = len(valid) == len(self.servers)
            recovered = []
            if not consistent and good is not None:
                targets = [s for s in self.servers if s not in valid]
                recovered = self._recover_replicas(file_id, meta, good, targets, valid)
            if consistent:
                status = "consistent"
            elif recovered:
                status = "recovered"
            else:
                status = "inconsistent"
            results.append({
                "file": file_id,
                "consistent": consistent,
                "states": states,
                "recovered": bool(recovered),
                "status": status,
            })
        log_event(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    # ------------------------------------------------------------------
    # System status and management
    # ------------------------------------------------------------------
    def status(self):
        sessions = self._load_sessions()
        distribution = self.store.scan_locations()
        servers = self.store.health()
        file_counts = {
            s: sum(1 for locs in distribution.values() if s in locs) for s in self.servers
        }
        return {
            "active_sessions": len(sessions),
            "max_clients": self.max_clients,
            "servers": servers,
            "file_counts": file_counts,
            "files": len(distribution),
        }

    def init_system(self):
        ensure_base_dirs()
        ensure_default_configs()
        if not os.path.exists(METADATA_FILE):
            self._write_metadata({})
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_base_dirs()
        return "System cleaned up."


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            pass
