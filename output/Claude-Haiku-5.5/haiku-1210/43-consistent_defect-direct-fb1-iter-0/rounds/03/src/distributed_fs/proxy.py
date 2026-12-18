"""Proxy server: sessions, permission checks, concurrency control and replica coordination."""

import os
import time
from contextlib import contextmanager

from distributed_fs.concurrency import OperationQueue, current_client_id, resource_lock
from distributed_fs.config import (
    USERS_CONFIG_FILE,
    ensure_default_configs,
    ensure_directories,
    hash_password,
    load_system_config,
    read_json,
)
from distributed_fs.errors import (
    AuthenticationError,
    DFSError,
    FileBusyError,
    FileExists,
    FileNotFound,
    InvalidRequest,
    PermissionDenied,
)
from distributed_fs.logger import log_event
from distributed_fs.permissions import check_permission, normalize_permission, validate_file_name
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster, checksum_of

BUSY_MESSAGE = "File is being written by another process. Please retry later."


def _credentials_match(record, password):
    """Check a password against a users.json record (plain or legacy hashed)."""
    if not isinstance(record, dict):
        return False
    if "password" in record:
        return record["password"] == password
    if "password_hash" in record:
        return record["password_hash"] == hash_password(password)
    return False


class Proxy:
    """Coordinates clients with storage servers.

    Each file is stored under the identifier ``{owner}_{file_name}`` and replicated
    to every configured storage server.
    """

    def __init__(self):
        ensure_directories()
        ensure_default_configs()
        self.system_config = load_system_config()
        ensure_directories(self.system_config["storage_servers"])
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.max_clients = int(self.system_config["max_clients"])
        self.servers = list(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.max_clients, self.timeout)
        self.storage = StorageCluster(self.servers, self.timeout)
        self.queue = OperationQueue(self.timeout)

    # ------------------------------------------------------------------ helpers

    def _session_user(self, session_id):
        if not session_id:
            raise AuthenticationError("Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise AuthenticationError("Please login first.")
        return session["username"]

    @contextmanager
    def _locked(self, identifier, shared=False, blocking=True):
        lock = resource_lock(identifier, shared=shared, blocking=blocking, timeout=self.timeout)
        try:
            lock.acquire()
        except FileBusyError:
            raise FileBusyError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _resolve(self, username, file_name):
        """Own file first, otherwise another user's file with the same name."""
        files, _ = self.storage.load_index()
        own = f"{username}_{file_name}"
        if own in files:
            return own
        matches = sorted(key for key, meta in files.items() if meta.get("file_name") == file_name)
        if not matches:
            raise FileNotFound("File not found.")
        return matches[0]

    def _entry(self, identifier):
        files, perms = self.storage.load_index()
        meta = files.get(identifier)
        if meta is None:
            raise FileNotFound("File not found.")
        return meta, perms.get(identifier, "private")

    def _check(self, username, owner, identifier, operation, level):
        allowed = check_permission(username, owner, operation, level)
        log_event(username, "PERMISSION_CHECK", identifier,
                  "granted" if allowed else "denied",
                  operation=operation, permission=level)
        return allowed

    def _authorize(self, username, owner, identifier, operation, level):
        if not self._check(username, owner, identifier, operation, level):
            raise PermissionDenied("Permission denied.")

    def _write_all(self, identifier, owner, content):
        """Synchronously write the content to every healthy storage server."""
        written = []
        for server in self.servers:
            if self.storage.write_replica(server, owner, identifier, content):
                written.append(server)
        return written

    def _first_available(self, identifier, owner, checksum):
        for server in self.servers:
            text = self.storage.read_replica(server, owner, identifier)
            if text is not None and checksum_of(text) == checksum:
                return text
        return None

    def _repair(self, identifier, owner, states, good):
        """Recover replicas that are missing, corrupt or unavailable from a good copy."""
        repaired = []
        for server, state in states.items():
            if state != "ok" and self.storage.write_replica(server, owner, identifier, good):
                repaired.append(server)
        if repaired:
            log_event("system", "RECOVER_REPLICA", identifier, "success",
                      servers=",".join(repaired))
        return repaired

    def _read_verified(self, identifier, owner, checksum):
        states = {}
        good = None
        for server in self.servers:
            text = self.storage.read_replica(server, owner, identifier)
            if text is None:
                states[server] = "missing" if self.storage.is_healthy(server) else "unavailable"
            elif checksum_of(text) != checksum:
                states[server] = "corrupt"
            else:
                states[server] = "ok"
                if good is None:
                    good = text
        if good is None:
            raise FileNotFound("File content is unavailable on all storage servers.")
        repaired = self._repair(identifier, owner, states, good)
        return good, repaired

    def _locations(self, identifier, owner, checksum):
        return [server for server in self.servers
                if self.storage.replica_state(server, owner, identifier, checksum) == "ok"]

    # --------------------------------------------------------------- session API

    def login(self, username, password):
        """Authenticate a user and register a session. Returns the session ID."""
        users = read_json(USERS_CONFIG_FILE, {"users": {}}).get("users", {})
        record = users.get(username)
        if not _credentials_match(record, password):
            log_event(username, "LOGIN_FAILED", None, "failure")
            raise AuthenticationError("Invalid username or password.")
        session_id = self.sessions.register(username, current_client_id(), os.getpid())
        log_event(username, "LOGIN_SUCCESS", None, "success", session=session_id[:8])
        return session_id

    def logout(self, session_id):
        username = self._session_user(session_id)
        self.sessions.remove(session_id)
        log_event(username, "LOGOUT", None, "success")

    # ----------------------------------------------------------------- file API

    def create_file(self, session_id, file_name, permission="private"):
        username = self._session_user(session_id)
        validate_file_name(file_name)
        level = normalize_permission(permission)
        identifier = f"{username}_{file_name}"
        with self._locked(identifier):
            files, _ = self.storage.load_index()
            if identifier in files:
                raise FileExists("File already exists.")
            with self.queue.operation(identifier, current_client_id(), "CREATE_FILE"):
                replicas = self._write_all(identifier, username, "")
                if not replicas:
                    raise DFSError("No storage server is available.")
                now = time.time()

                def mutate(files, perms):
                    files[identifier] = {
                        "owner": username,
                        "file_name": file_name,
                        "size": 0,
                        "checksum": checksum_of(""),
                        "created": now,
                        "modified": now,
                        "replicas": replicas,
                    }
                    perms[identifier] = level

                self.storage.update_index(mutate)
        log_event(username, "CREATE_FILE", file_name, "success", permission=level)

    def read_file(self, session_id, file_name):
        username = self._session_user(session_id)
        identifier = self._resolve(username, file_name)
        with self._locked(identifier, shared=True):
            meta, level = self._entry(identifier)
            self._authorize(username, meta["owner"], identifier, "read", level)
            with self.queue.operation(identifier, current_client_id(), "READ_FILE"):
                content, _ = self._read_verified(identifier, meta["owner"], meta["checksum"])
        log_event(username, "READ_FILE", file_name, "success")
        return content

    def write_file(self, session_id, file_name, content):
        username = self._session_user(session_id)
        identifier = self._resolve(username, file_name)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise InvalidRequest("File exceeds the maximum allowed size.")
        with self._locked(identifier, blocking=False):
            meta, level = self._entry(identifier)
            self._authorize(username, meta["owner"], identifier, "write", level)
            with self.queue.operation(identifier, current_client_id(), "WRITE_FILE"):
                written = self._write_all(identifier, meta["owner"], content)
                if not written:
                    raise DFSError("No storage server is available.")
                now = time.time()

                def mutate(files, perms):
                    entry = files.get(identifier)
                    if entry is None:
                        raise FileNotFound("File not found.")
                    entry.update({
                        "size": size,
                        "checksum": checksum_of(content),
                        "modified": now,
                        "replicas": written,
                    })

                self.storage.update_index(mutate)
        log_event(username, "WRITE_FILE", file_name, "success", size=size)

    def delete_file(self, session_id, file_name):
        username = self._session_user(session_id)
        identifier = self._resolve(username, file_name)
        with self._locked(identifier):
            meta, level = self._entry(identifier)
            self._authorize(username, meta["owner"], identifier, "delete", level)
            with self.queue.operation(identifier, current_client_id(), "DELETE_FILE"):
                for server in self.servers:
                    self.storage.delete_replica(server, meta["owner"], identifier)

                def mutate(files, perms):
                    files.pop(identifier, None)
                    perms.pop(identifier, None)

                self.storage.update_index(mutate)
        log_event(username, "DELETE_FILE", file_name, "success")

    def search_files(self, session_id, keyword):
        username = self._session_user(session_id)
        if not keyword:
            raise InvalidRequest("Search keyword is required.")
        kw = keyword.lower()
        files, perms = self.storage.load_index()
        results = []
        for identifier in sorted(files):
            meta = files[identifier]
            owner = meta["owner"]
            name = meta["file_name"]
            level = perms.get(identifier, "private")
            if not self._check(username, owner, identifier, "read", level):
                continue
            matched = None
            if kw in name.lower():
                matched = "name"
            else:
                text = self._first_available(identifier, owner, meta["checksum"])
                if text is not None and kw in text.lower():
                    matched = "content"
            if matched:
                results.append({
                    "identifier": identifier,
                    "file_name": name,
                    "owner": owner,
                    "match": matched,
                    "locations": self._locations(identifier, owner, meta["checksum"]),
                })
        log_event(username, "SEARCH", keyword, "success", matches=len(results))
        return results

    def list_files(self, session_id):
        username = self._session_user(session_id)
        files, perms = self.storage.load_index()
        result = []
        for identifier in sorted(files):
            meta = files[identifier]
            if meta["owner"] != username:
                continue
            distribution = {
                server: self.storage.replica_state(server, meta["owner"], identifier, meta["checksum"])
                for server in self.servers
            }
            result.append({
                "identifier": identifier,
                "file_name": meta["file_name"],
                "permission": perms.get(identifier, "private"),
                "size": meta["size"],
                "distribution": distribution,
            })
        log_event(username, "LIST_FILES", None, "success", files=len(result))
        return result

    def integrity_check(self, session_id):
        username = self._session_user(session_id)
        files, _ = self.storage.load_index()
        report = []
        for identifier in sorted(files):
            meta = files[identifier]
            owner = meta["owner"]
            checksum = meta["checksum"]
            with self._locked(identifier):
                states = {server: self.storage.replica_state(server, owner, identifier, checksum)
                          for server in self.servers}
                good = self._first_available(identifier, owner, checksum)
                repaired = []
                if good is None:
                    status = "unrecoverable"
                elif all(state == "ok" for state in states.values()):
                    status = "consistent"
                else:
                    repaired = self._repair(identifier, owner, states, good)
                    unresolved = [s for s, st in states.items() if st != "ok" and s not in repaired]
                    status = "recovered" if not unresolved else "degraded"
            report.append({
                "identifier": identifier,
                "file_name": meta["file_name"],
                "owner": owner,
                "replicas": states,
                "status": status,
                "repaired": repaired,
            })
        log_event(username, "INTEGRITY_CHECK", None, "success", files=len(report))
        return report

    def status(self):
        files, _ = self.storage.load_index()
        servers = {}
        for server in self.servers:
            healthy = self.storage.is_healthy(server)
            count = 0
            if healthy:
                count = sum(1 for identifier, meta in files.items()
                            if os.path.isfile(self.storage.replica_path(server, meta["owner"], identifier)))
            servers[server] = {"healthy": healthy, "files": count}
        return {
            "active_sessions": len(self.sessions.active_sessions()),
            "max_clients": self.max_clients,
            "servers": servers,
            "total_files": len(files),
        }
