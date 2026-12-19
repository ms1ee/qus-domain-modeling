"""Proxy layer: the single entry point between clients and the storage servers.

Responsibilities: authentication, permission checks, replication across the
storage servers, replica health checks and recovery, file metadata index,
operation queues and cache invalidation.
"""

import hashlib
import hmac
import os
import shutil

from distributed_fs.locking import FileLock
from distributed_fs.logger import log_event
from distributed_fs.sessions import SessionStore
from distributed_fs.settings import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_ALIASES,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    TEMP_DIR,
    USERS_FILE,
    FSError,
    ensure_layout,
    load_system_config,
    now_iso,
    read_json,
    validate_file_name,
    write_json,
)

BUSY_MESSAGE = "File is being written by another process, please retry later."


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def make_identifier(owner, name):
    return f"{owner}_{name}"


def _atomic_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
    os.replace(tmp_path, path)


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.storage_servers = list(self.system_config["storage_servers"])
        self.timeout = self.system_config["operation_timeout"]
        self.max_clients = self.system_config["max_clients"]
        self.sessions = SessionStore(self.max_clients, self.timeout)

    # ------------------------------------------------------------------ session

    def login(self, username, password):
        users = read_json(USERS_FILE, {})
        record = users.get(username) if isinstance(users, dict) else None
        if not isinstance(record, dict):
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "unknown user")
            raise FSError("User not found.")
        if not hmac.compare_digest(str(record.get("password", "")), str(password)):
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "wrong password")
            raise FSError("Invalid password.")
        session_id = self.sessions.register(username)
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username, _ = self._session_info(session_id)
        self.sessions.remove(session_id)
        log_event(username, "LOGOUT", "-", "SUCCESS")

    def _session_info(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        rec = self.sessions.get(session_id)
        if not rec or rec.get("status") != "online":
            raise FSError("Please login first.")
        return rec["username"], rec.get("client_id", "")

    # ------------------------------------------------------------- index/meta

    def _load_index(self):
        index = read_json(PERMISSIONS_FILE, {})
        return index if isinstance(index, dict) else {}

    def _modify_index(self, mutator):
        lock = FileLock("index", timeout=self.timeout)
        if not lock.acquire():
            raise FSError("System busy, please retry later.")
        try:
            index = self._load_index()
            result = mutator(index)
            write_json(PERMISSIONS_FILE, index)
            return result
        finally:
            lock.release()

    def _resolve(self, username, name):
        """Own file of that name first, otherwise another user's file of that name."""
        index = self._load_index()
        own = make_identifier(username, name)
        if own in index:
            return own, index[own]
        for ident in sorted(index):
            rec = index[ident]
            if rec.get("name") == name:
                return ident, rec
        raise FSError("File not found.")

    @staticmethod
    def _is_allowed(username, rec, operation):
        """Access matrix: owner = full; full(shared) = all; writable = read/write;
        readonly = read; private = owner only."""
        if username == rec.get("owner"):
            return True
        level = rec.get("permission")
        if level == "full":
            return True
        if level == "writable":
            return operation in ("read", "write")
        if level == "readonly":
            return operation == "read"
        return False

    def _authorize(self, username, ident, rec, operation):
        allowed = self._is_allowed(username, rec, operation)
        level = rec.get("permission")
        log_event(
            username,
            "PERMISSION_CHECK",
            ident,
            "ALLOWED" if allowed else "DENIED",
            f"operation={operation} permission={level}",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _record_queue(self, ident, client_id, username, operation):
        """Append a request record to temp/queue_<file>.json (file is kept afterwards)."""
        lock = FileLock("queue_" + ident, timeout=self.timeout)
        if not lock.acquire():
            return
        try:
            path = os.path.join(TEMP_DIR, f"queue_{ident}.json")
            data = read_json(path, {"file": ident, "entries": []})
            entries = data.get("entries", []) if isinstance(data, dict) else []
            entries.append({
                "client_id": client_id,
                "user": username,
                "operation": operation,
                "timestamp": now_iso(),
            })
            write_json(path, {"file": ident, "entries": entries[-1000:]})
        finally:
            lock.release()

    # --------------------------------------------------------------- replicas

    def _replica_path(self, server, owner, ident):
        return os.path.join(SERVERS_DIR, server, owner, ident)

    def _write_replicas(self, ident, owner, data):
        """Synchronous write to every storage server."""
        for server in self.storage_servers:
            _atomic_write(self._replica_path(server, owner, ident), data)

    def _inspect_replicas(self, ident, rec):
        """Return ({server: OK|MISSING|CORRUPT}, good_bytes_or_None). Does not repair."""
        owner = rec["owner"]
        expected = rec.get("checksum")
        status = {}
        good = None
        for server in self.storage_servers:
            path = self._replica_path(server, owner, ident)
            if not os.path.isfile(path):
                status[server] = "MISSING"
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                status[server] = "MISSING"
                continue
            if expected and _sha256(data) != expected:
                status[server] = "CORRUPT"
                continue
            status[server] = "OK"
            if good is None:
                good = data
        return status, good

    def _repair_replicas(self, ident, rec, status, good):
        repaired = []
        for server, state in status.items():
            if state != "OK":
                _atomic_write(self._replica_path(server, rec["owner"], ident), good)
                repaired.append(server)
        return repaired

    def _recover_replicas(self, ident, rec):
        status, good = self._inspect_replicas(ident, rec)
        repaired = []
        if good is not None and any(state != "OK" for state in status.values()):
            repaired = self._repair_replicas(ident, rec, status, good)
        return status, good, repaired

    def _invalidate_caches(self, name):
        """Drop a file from every client's local cache so no stale copy survives."""
        if not os.path.isdir(CLIENTS_DIR):
            return
        for entry in os.listdir(CLIENTS_DIR):
            path = os.path.join(CLIENTS_DIR, entry, "cache", name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    # ---------------------------------------------------------- file operations

    def create_file(self, session_id, file_name, permission):
        username, client_id = self._session_info(session_id)
        name = validate_file_name(file_name)
        level = PERMISSION_ALIASES.get(str(permission).lower())
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, or private.")
        ident = make_identifier(username, name)
        lock = FileLock(ident, timeout=0)
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        try:
            if ident in self._load_index():
                raise FSError("File already exists.")
            empty = b""
            self._write_replicas(ident, username, empty)
            record = {
                "name": name,
                "owner": username,
                "permission": level,
                "created": now_iso(),
                "modified": now_iso(),
                "size": 0,
                "checksum": _sha256(empty),
                "replicas": list(self.storage_servers),
            }

            def mutate(index):
                if ident in index:
                    raise FSError("File already exists.")
                index[ident] = record

            self._modify_index(mutate)
        finally:
            lock.release()
        log_event(username, "CREATE_FILE", ident, "SUCCESS", f"permission={level}")
        self._record_queue(ident, client_id, username, "CREATE")

    def read_file(self, session_id, file_name):
        username, client_id = self._session_info(session_id)
        validate_file_name(file_name)
        ident, rec = self._resolve(username, file_name)
        self._authorize(username, ident, rec, "read")
        lock = FileLock(ident, shared=True, timeout=self.timeout)
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        try:
            status, data, repaired = self._recover_replicas(ident, rec)
        finally:
            lock.release()
        if data is None:
            log_event(username, "READ_FILE", ident, "FAILURE", "no healthy replica")
            raise FSError("File data is unavailable on all storage servers.")
        if repaired:
            log_event(username, "RECOVER_REPLICA", ident, "RECOVERED", f"servers={','.join(repaired)}")
        log_event(username, "READ_FILE", ident, "SUCCESS")
        self._record_queue(ident, client_id, username, "READ")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        username, client_id = self._session_info(session_id)
        validate_file_name(file_name)
        data = str(content).encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise FSError("File exceeds the maximum size of 500KB.")
        ident, rec = self._resolve(username, file_name)
        self._authorize(username, ident, rec, "write")
        lock = FileLock(ident, timeout=0)
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        try:
            self._write_replicas(ident, rec["owner"], data)

            def mutate(index):
                entry = index.get(ident)
                if entry is None:
                    raise FSError("File not found.")
                entry.update(size=len(data), checksum=_sha256(data), modified=now_iso())

            self._modify_index(mutate)
        finally:
            lock.release()
        self._invalidate_caches(rec["name"])
        log_event(username, "WRITE_FILE", ident, "SUCCESS", f"size={len(data)}")
        self._record_queue(ident, client_id, username, "WRITE")

    def delete_file(self, session_id, file_name):
        username, client_id = self._session_info(session_id)
        validate_file_name(file_name)
        ident, rec = self._resolve(username, file_name)
        self._authorize(username, ident, rec, "delete")
        lock = FileLock(ident, timeout=0)
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        try:
            for server in self.storage_servers:
                try:
                    os.remove(self._replica_path(server, rec["owner"], ident))
                except OSError:
                    pass
            self._modify_index(lambda index: index.pop(ident, None))
        finally:
            lock.release()
        self._invalidate_caches(rec["name"])
        log_event(username, "DELETE_FILE", ident, "SUCCESS")
        self._record_queue(ident, client_id, username, "DELETE")

    def check_access(self, session_id, file_name, operation="read"):
        """Permission check used by the client on cache hits. Returns the file identifier."""
        username, _ = self._session_info(session_id)
        validate_file_name(file_name)
        ident, rec = self._resolve(username, file_name)
        self._authorize(username, ident, rec, operation)
        return ident

    def search(self, session_id, keyword):
        username, _ = self._session_info(session_id)
        needle = str(keyword).lower()
        results = []
        for ident, rec in sorted(self._load_index().items()):
            if needle not in str(rec.get("name", "")).lower():
                continue
            if not self._is_allowed(username, rec, "read"):
                continue
            locations = [
                server for server in self.storage_servers
                if os.path.isfile(self._replica_path(server, rec["owner"], ident))
            ]
            results.append({
                "identifier": ident,
                "name": rec["name"],
                "owner": rec["owner"],
                "permission": rec["permission"],
                "locations": locations,
            })
        log_event(username, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        username, _ = self._session_info(session_id)
        target = owner or username
        rows = []
        for ident, rec in sorted(self._load_index().items()):
            if rec.get("owner") != target or not self._is_allowed(username, rec, "read"):
                continue
            replicas = {
                server: ("OK" if os.path.isfile(self._replica_path(server, target, ident)) else "MISSING")
                for server in self.storage_servers
            }
            rows.append({
                "identifier": ident,
                "name": rec.get("name"),
                "owner": target,
                "permission": rec.get("permission"),
                "size": rec.get("size", 0),
                "replicas": replicas,
            })
        log_event(username, "LIST_FILES", target, "SUCCESS", f"files={len(rows)}")
        return rows

    # ------------------------------------------------------------ system level

    def integrity_check(self):
        results = []
        for ident, rec in sorted(self._load_index().items()):
            lock = FileLock(ident, shared=True, timeout=self.timeout)
            if not lock.acquire():
                results.append({"identifier": ident, "state": "BUSY", "replicas": {}, "repaired": []})
                continue
            try:
                status, good = self._inspect_replicas(ident, rec)
                repaired = []
                if good is None:
                    state = "UNRECOVERABLE"
                elif all(value == "OK" for value in status.values()):
                    state = "CONSISTENT"
                else:
                    repaired = self._repair_replicas(ident, rec, status, good)
                    state = "RECOVERED"
            finally:
                lock.release()
            results.append({
                "identifier": ident,
                "state": state,
                "replicas": status,
                "repaired": repaired,
            })
        log_event("system", "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(results)}")
        return results

    def system_status(self):
        servers = {}
        for server in self.storage_servers:
            path = os.path.join(SERVERS_DIR, server)
            healthy = os.path.isdir(path) and os.access(path, os.W_OK)
            servers[server] = "ONLINE" if healthy else "OFFLINE"
        files = {}
        for ident, rec in sorted(self._load_index().items()):
            files[ident] = [
                server for server in self.storage_servers
                if os.path.isfile(self._replica_path(server, rec["owner"], ident))
            ]
        return {
            "active_sessions": self.sessions.count(),
            "max_clients": self.max_clients,
            "servers": servers,
            "files": files,
        }

    def init_system(self):
        ensure_layout()
        log_event("system", "INIT_SYSTEM", "all", "SUCCESS")

    def cleanup(self):
        """Delete user data: contents of servers/, clients/, logs/ and file records.
        Configuration files in config/ (users, system settings) are preserved."""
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
                if entry.startswith("queue_") and entry.endswith(".json"):
                    try:
                        os.remove(os.path.join(TEMP_DIR, entry))
                    except OSError:
                        pass
        write_json(PERMISSIONS_FILE, {})
        ensure_layout()
        log_event("system", "CLEANUP", "all", "SUCCESS")
