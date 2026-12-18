"""Proxy layer: sessions, permission checks, replication, auditing and status."""
import functools
import os
import shutil
import time

from distributed_fs.bootstrap import ensure_base_dirs, load_system_config, load_users
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.operation_queue import record_operation
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, STORAGE_SERVERS
from distributed_fs.permissions import (
    DEFAULT_LEVEL,
    get_level,
    is_allowed,
    is_valid_level,
    remove_level,
    set_level,
)
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster, make_identifier, sha256_hex, validate_file_name

BUSY_MESSAGE = "File is being written by another process. Please retry later."


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _audited(operation):
    """Decorator that logs failed operations (successful ones are logged inside)."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(self, session_id, name, *args):
            try:
                return func(self, session_id, name, *args)
            except FSError as exc:
                session = self.sessions.get(session_id)
                user = session["username"] if session else "-"
                log_operation(user, operation, name, "FAILED", str(exc))
                raise
        return wrapper
    return decorator


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                os.remove(full)
        except OSError:
            pass


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        self.system_config = load_system_config()
        self.max_file_size = int(self.system_config.get("max_file_size", 512000))
        self.sessions = SessionManager(self.system_config.get("max_clients", 3))
        self.storage = StorageCluster(self.system_config.get("storage_servers", STORAGE_SERVERS))

    # ------------------------------------------------------------ sessions
    def login(self, username, password, client_id=None):
        client_id = client_id or f"client_{os.getpid()}"
        users = load_users()
        record = users.get(username)
        if record is None:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "unknown user")
            raise FSError("User does not exist.")
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
            raise FSError("Incorrect password.")
        try:
            session = self.sessions.create(client_id, username)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                      f"session={session['session_id']} client={client_id}")
        return session

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            return False
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS", f"client={session.get('client_id')}")
        return True

    def _session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Invalid or expired session. Please login again.")
        return session

    # ------------------------------------------------------------ helpers
    def _resolve(self, user, name):
        """Current user's file first, otherwise another user's file of that name."""
        validate_file_name(name)
        index = self.storage.load_index()
        entry = index.get(make_identifier(user, name))
        if isinstance(entry, dict):
            return entry
        candidates = sorted(
            (e for e in index.values() if isinstance(e, dict) and e.get("name") == name),
            key=lambda e: str(e.get("owner", "")),
        )
        if candidates:
            return candidates[0]
        raise FSError("File not found.")

    def _check_permission(self, session, entry, operation):
        user = session["username"]
        identifier = entry["identifier"]
        level = get_level(identifier) or DEFAULT_LEVEL
        is_owner = entry.get("owner") == user
        allowed = is_allowed(level, is_owner, operation)
        log_operation(user, "PERMISSION_CHECK", identifier,
                      "GRANTED" if allowed else "DENIED",
                      f"operation={operation} permission={level} owner={entry.get('owner')}")
        if not allowed:
            raise FSError("Permission denied.")

    def _record(self, identifier, session, operation):
        record_operation(identifier, session.get("client_id", "-"), operation)

    # ------------------------------------------------------------ file operations
    @_audited("CREATE_FILE")
    def create_file(self, session_id, name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(name)
        if not is_valid_level(permission):
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        identifier = make_identifier(user, name)
        lock = FileLock(f"file_{identifier}")
        if not lock.acquire(wait=0.0):
            raise FSError(BUSY_MESSAGE)
        try:
            entry = {
                "identifier": identifier,
                "owner": user,
                "name": name,
                "created": _now(),
                "modified": _now(),
                "size": 0,
                "sha256": sha256_hex(b""),
                "replicas": list(self.storage.servers),
            }

            def insert(index):
                if identifier in index:
                    raise FSError("File already exists.")
                index[identifier] = entry

            self.storage.update_index(insert)
            written = self.storage.write_all(user, identifier, b"")
            if not written:
                self.storage.update_index(lambda index: index.pop(identifier, None))
                raise FSError("Storage unavailable: file could not be created.")
            set_level(identifier, permission)
            self._record(identifier, session, "CREATE")
            log_operation(user, "CREATE_FILE", identifier, "SUCCESS", f"permission={permission}")
        finally:
            lock.release()

    @_audited("READ_FILE")
    def read_file(self, session_id, name):
        session = self._session(session_id)
        user = session["username"]
        entry = self._resolve(user, name)
        self._check_permission(session, entry, "read")
        data, repaired = self.storage.fetch(entry)
        if repaired:
            log_operation(user, "RECOVER_REPLICA", entry["identifier"], "SUCCESS",
                          f"restored_on={','.join(repaired)}")
        self._record(entry["identifier"], session, "READ")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise FSError("File is not a valid text file.")
        log_operation(user, "READ_FILE", entry["identifier"], "SUCCESS", f"size={len(data)}")
        return text

    @_audited("WRITE_FILE")
    def write_file(self, session_id, name, content):
        session = self._session(session_id)
        user = session["username"]
        entry = self._resolve(user, name)
        self._check_permission(session, entry, "write")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError(f"File exceeds the {self.max_file_size // 1024}KB size limit.")
        identifier = entry["identifier"]
        lock = FileLock(f"file_{identifier}")
        if not lock.acquire(wait=0.0):
            raise FSError(BUSY_MESSAGE)
        written = []
        try:
            written = self.storage.write_all(entry["owner"], identifier, data)
            if not written:
                raise FSError("Storage unavailable: write failed.")
            digest = sha256_hex(data)

            def update(index):
                current = index.get(identifier)
                if isinstance(current, dict):
                    current.update(size=len(data), sha256=digest, modified=_now(), replicas=list(written))

            self.storage.update_index(update)
            self._record(identifier, session, "WRITE")
        finally:
            lock.release()
        log_operation(user, "WRITE_FILE", identifier, "SUCCESS",
                      f"size={len(data)} replicas={','.join(written)}")

    @_audited("DELETE_FILE")
    def delete_file(self, session_id, name):
        session = self._session(session_id)
        user = session["username"]
        entry = self._resolve(user, name)
        self._check_permission(session, entry, "delete")
        identifier = entry["identifier"]
        lock = FileLock(f"file_{identifier}")
        if not lock.acquire(wait=0.0):
            raise FSError(BUSY_MESSAGE)
        try:
            self.storage.delete_all(entry["owner"], identifier)
            self.storage.update_index(lambda index: index.pop(identifier, None))
            remove_level(identifier)
            self._record(identifier, session, "DELETE")
            log_operation(user, "DELETE_FILE", identifier, "SUCCESS")
        finally:
            lock.release()

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        owner = owner or user
        results = []
        for identifier, entry in sorted(self.storage.load_index().items()):
            if not isinstance(entry, dict) or entry.get("owner") != owner:
                continue
            level = get_level(identifier) or DEFAULT_LEVEL
            if owner != user and not is_allowed(level, False, "read"):
                continue
            results.append({
                "identifier": identifier,
                "name": entry.get("name"),
                "owner": owner,
                "permission": level,
                "size": entry.get("size", 0),
                "created": entry.get("created"),
                "locations": self.storage.locations(entry),
            })
        log_operation(user, "LIST_FILES", owner, "SUCCESS", f"count={len(results)}")
        return results

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = str(keyword).lower()
        index = self.storage.load_index()

        # Scan every storage server directory so all physical locations are found.
        locations = {}
        for server in self.storage.servers:
            base = os.path.join(SERVERS_DIR, server)
            if not os.path.isdir(base):
                continue
            for owner_dir in os.listdir(base):
                owner_path = os.path.join(base, owner_dir)
                if not os.path.isdir(owner_path):
                    continue
                for file_name in os.listdir(owner_path):
                    if needle in file_name.lower():
                        locations.setdefault(file_name, set()).add(server)

        results = []
        for identifier in sorted(locations):
            entry = index.get(identifier)
            if not isinstance(entry, dict):
                continue
            level = get_level(identifier) or DEFAULT_LEVEL
            if not is_allowed(level, entry.get("owner") == user, "read"):
                continue
            results.append({
                "identifier": identifier,
                "owner": entry.get("owner"),
                "name": entry.get("name"),
                "locations": sorted(locations[identifier]),
            })
        log_operation(user, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    # ------------------------------------------------------------ system operations
    def integrity_check(self):
        index = self.storage.load_index()
        results = [self.storage.check_entry(entry) for _, entry in sorted(index.items())
                   if isinstance(entry, dict)]
        log_operation("-", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    def status(self):
        active = self.sessions.active()
        return {
            "active_sessions": len(active),
            "max_clients": self.sessions.max_clients,
            "sessions": [{"username": s.get("username"), "client_id": s.get("client_id")} for s in active],
            "servers": {s: ("online" if self.storage.is_healthy(s) else "offline")
                        for s in self.storage.servers},
            "files": self.storage.distribution(),
        }

    def cleanup(self):
        """Delete user data: contents of servers/, clients/ and logs/. config/ is kept."""
        for root in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(root)
        ensure_base_dirs()
        log_operation("-", "CLEANUP", "-", "SUCCESS", "user data removed")
