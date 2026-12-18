"""Proxy tier: authentication, permission enforcement, replication and recovery."""

import hashlib
import os
import re
import shutil
import time
from collections import Counter
from contextlib import contextmanager

from distributed_fs import config
from distributed_fs.config import read_json, write_json
from distributed_fs.errors import DFSError
from distributed_fs.filelock import locked
from distributed_fs.logger import log_operation
from distributed_fs.op_queue import enqueue
from distributed_fs.permissions import (
    ACTION_DELETE,
    ACTION_READ,
    ACTION_WRITE,
    AccessController,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageServer

NAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,100}")
BUSY_MESSAGE = "System is busy, please retry later."
WRITING_MESSAGE = "File is being written by another process, please retry later."

STATE_OK = "OK"
STATE_MISSING = "MISSING"
STATE_UNAVAILABLE = "UNAVAILABLE"


def _valid_name(name):
    return (isinstance(name, str) and name not in (".", "..")
            and NAME_PATTERN.fullmatch(name) is not None)


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        except OSError:
            pass


@contextmanager
def _audited(username, operation, target):
    """Log the outcome of an operation (success or failure)."""
    try:
        yield
    except DFSError as exc:
        log_operation(username, operation, target, f"FAILURE: {exc}")
        raise
    log_operation(username, operation, target, "SUCCESS")


class Proxy:
    """Proxy server: the single entry point for all file operations."""

    def __init__(self):
        self.initialize()
        system = read_json(config.SYSTEM_FILE, config.DEFAULT_SYSTEM)
        self.server_ids = [str(s) for s in system.get("storage_servers", list(config.SERVER_IDS))]
        self.timeout = float(system.get("operation_timeout", config.OPERATION_TIMEOUT))
        self.max_clients = int(system.get("max_clients", config.MAX_CLIENTS))
        self.cache_capacity = int(system.get("cache_capacity", config.CACHE_CAPACITY))
        self.max_file_size = int(system.get("max_file_size", config.MAX_FILE_SIZE))
        self.system_config = {
            "cache_size": self.cache_capacity,
            "max_clients": self.max_clients,
            "operation_timeout": self.timeout,
            "max_file_size": self.max_file_size,
            "storage_server_count": len(self.server_ids),
            "storage_servers": list(self.server_ids),
        }
        self.servers = {
            sid: StorageServer(sid, os.path.join(config.SERVERS_DIR, sid))
            for sid in self.server_ids
        }
        self.access = AccessController()
        self.sessions = SessionManager(max_clients=self.max_clients)

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def initialize(self):
        """Create directory structure and default configuration."""
        config.ensure_directories()
        config.ensure_config_files()

    def cleanup(self):
        """Delete user data: contents of servers/, clients/ and logs/."""
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            _clear_directory(directory)
        config.ensure_directories()

    def config_summary(self):
        return {
            "storage_server_count": len(self.server_ids),
            "max_clients": self.max_clients,
            "cache_capacity": self.cache_capacity,
            "operation_timeout": self.timeout,
        }

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def login(self, username, password):
        users = read_json(config.USERS_FILE, config.DEFAULT_USERS)
        entry = users.get(username) if isinstance(users, dict) else None
        if not isinstance(entry, dict) or entry.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE: invalid credentials")
            raise DFSError("Invalid username or password.")
        session_id = self.sessions.create(username, f"client_{os.getpid()}")
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise DFSError("Please login first.")
        return session

    # ------------------------------------------------------------------
    # Index and helpers
    # ------------------------------------------------------------------
    def _index(self):
        index = read_json(config.INDEX_FILE, {})
        return index if isinstance(index, dict) else {}

    def _update_index(self, mutator):
        with locked("file_index", timeout=self.timeout, wait=5, busy_message=BUSY_MESSAGE):
            index = self._index()
            result = mutator(index)
            write_json(config.INDEX_FILE, index)
        return result

    def _resolve(self, username, file_name, index):
        """Resolve a file name to a file identifier.

        Prefers the current user's file, otherwise another user's file of that name.
        """
        own = f"{username}_{file_name}"
        if own in index:
            return own
        matches = sorted(fid for fid, meta in index.items()
                         if meta.get("file_name") == file_name)
        return matches[0] if matches else None

    def _allowed(self, username, meta, file_id, action):
        return self.access.is_allowed(username, meta["owner"], file_id, action)

    def _authorize(self, username, meta, file_id, action):
        if not self._allowed(username, meta, file_id, action):
            raise DFSError("Permission denied.")

    def _write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every healthy storage server."""
        written = []
        for sid in self.server_ids:
            srv = self.servers[sid]
            if not srv.is_healthy():
                continue
            try:
                srv.write(owner, file_id, content)
                written.append(sid)
            except OSError:
                continue
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def _replica_status(self, owner, file_id):
        status = {}
        for sid in self.server_ids:
            srv = self.servers[sid]
            if not srv.is_healthy():
                status[sid] = STATE_UNAVAILABLE
            elif srv.exists(owner, file_id):
                status[sid] = STATE_OK
            else:
                status[sid] = STATE_MISSING
        return status

    def _replica_states(self, owner, file_id):
        """Return {server_id: (state, content)} for every storage server."""
        states = {}
        for sid in self.server_ids:
            srv = self.servers[sid]
            if not srv.is_healthy():
                states[sid] = (STATE_UNAVAILABLE, None)
                continue
            content = srv.read(owner, file_id)
            if content is None:
                states[sid] = (STATE_MISSING, None)
            else:
                states[sid] = (STATE_OK, content)
        return states

    def _repair(self, owner, file_id):
        """Recover missing or divergent replicas from the majority copy."""
        states = self._replica_states(owner, file_id)
        contents = [content for state, content in states.values() if state == STATE_OK]
        if not contents:
            return []
        majority = Counter(contents).most_common(1)[0][0]
        repaired = []
        for sid, (state, content) in states.items():
            if state == STATE_UNAVAILABLE:
                continue
            if state == STATE_MISSING or content != majority:
                try:
                    self.servers[sid].write(owner, file_id, majority)
                    repaired.append(sid)
                except OSError:
                    continue
        if repaired:
            log_operation("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                          servers=",".join(repaired))
        return repaired

    def _try_repair(self, owner, file_id):
        """Attempt recovery without waiting; skip if a writer holds the file."""
        try:
            with locked(f"file_{file_id}", timeout=self.timeout, wait=0,
                        busy_message=WRITING_MESSAGE):
                return self._repair(owner, file_id)
        except DFSError:
            return []

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        with _audited(username, "CREATE_FILE", file_name):
            if not _valid_name(file_name):
                raise DFSError("Invalid file name.")
            if permission not in config.PERMISSION_LEVELS:
                raise DFSError("Invalid permission. Use full, writable, readonly or private.")
            file_id = f"{username}_{file_name}"
            with locked(f"file_{file_id}", timeout=self.timeout, wait=0,
                        busy_message=WRITING_MESSAGE):
                if file_id in self._index():
                    raise DFSError("File already exists.")
                replicas = self._write_replicas(username, file_id, "")
                self.access.set_level(file_id, permission)
                now = time.time()
                entry = {
                    "file_name": file_name,
                    "owner": username,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "replicas": replicas,
                }
                self._update_index(lambda idx: idx.__setitem__(file_id, entry))

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        with _audited(username, "READ_FILE", file_name):
            index = self._index()
            file_id = self._resolve(username, file_name, index)
            if file_id is None:
                raise DFSError("File not found.")
            meta = index[file_id]
            self._authorize(username, meta, file_id, ACTION_READ)
            self._try_repair(meta["owner"], file_id)
            states = self._replica_states(meta["owner"], file_id)
            for state, content in states.values():
                if state == STATE_OK:
                    return content
            raise DFSError("No available replica for this file.")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        with _audited(username, "WRITE_FILE", file_name):
            size = len(content.encode("utf-8"))
            if size > self.max_file_size:
                raise DFSError("File exceeds the 500KB size limit.")
            index = self._index()
            file_id = self._resolve(username, file_name, index)
            if file_id is None:
                raise DFSError("File not found.")
            meta = index[file_id]
            self._authorize(username, meta, file_id, ACTION_WRITE)
            with locked(f"file_{file_id}", timeout=self.timeout, wait=0,
                        busy_message=WRITING_MESSAGE):
                enqueue(file_id, session.get("client_id", "unknown"), "WRITE_FILE")
                replicas = self._write_replicas(meta["owner"], file_id, content)

                def mutate(idx):
                    if file_id in idx:
                        idx[file_id].update(size=size, replicas=replicas,
                                            modified=time.time())

                self._update_index(mutate)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        with _audited(username, "DELETE_FILE", file_name):
            index = self._index()
            file_id = self._resolve(username, file_name, index)
            if file_id is None:
                raise DFSError("File not found.")
            meta = index[file_id]
            self._authorize(username, meta, file_id, ACTION_DELETE)
            with locked(f"file_{file_id}", timeout=self.timeout, wait=0,
                        busy_message=WRITING_MESSAGE):
                for srv in self.servers.values():
                    try:
                        srv.delete(meta["owner"], file_id)
                    except OSError:
                        continue
                self._update_index(lambda idx: idx.pop(file_id, None))
                self.access.remove(file_id)

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        username = session["username"]
        target_owner = owner or username
        results = []
        index = self._index()
        for file_id, meta in sorted(index.items()):
            if meta.get("owner") != target_owner:
                continue
            if not self._allowed(username, meta, file_id, ACTION_READ):
                continue
            results.append({
                "file_id": file_id,
                "file_name": meta.get("file_name"),
                "owner": meta.get("owner"),
                "permission": self.access.get_level(file_id),
                "size": meta.get("size", 0),
                "replicas": self._replica_status(meta["owner"], file_id),
            })
        return results

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        username = session["username"]
        needle = keyword.lower()
        results = []
        index = self._index()
        for file_id, meta in sorted(index.items()):
            if needle not in str(meta.get("file_name", "")).lower():
                continue
            if not self._allowed(username, meta, file_id, ACTION_READ):
                continue
            status = self._replica_status(meta["owner"], file_id)
            results.append({
                "file_id": file_id,
                "file_name": meta.get("file_name"),
                "owner": meta.get("owner"),
                "permission": self.access.get_level(file_id),
                "locations": [sid for sid, state in status.items() if state == STATE_OK],
            })
        log_operation(username, "SEARCH_FILE", keyword, "SUCCESS", matches=len(results))
        return results

    def integrity(self, session_id):
        session = self._session(session_id)
        username = session["username"]
        results = []
        index = self._index()
        for file_id, meta in sorted(index.items()):
            states = self._replica_states(meta["owner"], file_id)
            ok_contents = [c for state, c in states.values() if state == STATE_OK]
            if not ok_contents:
                status = "LOST"
            else:
                digests = {_digest(c) for c in ok_contents}
                size_ok = all(len(c.encode("utf-8")) == meta.get("size", 0)
                              for c in ok_contents)
                if len(digests) > 1 or not size_ok:
                    status = "INCONSISTENT"
                elif len(ok_contents) < len(states):
                    status = "DEGRADED"
                else:
                    status = "CONSISTENT"
            results.append({
                "file_id": file_id,
                "status": status,
                "replicas": {sid: state for sid, (state, _) in states.items()},
            })
        log_operation(username, "INTEGRITY_CHECK", "-", "SUCCESS", files=len(results))
        return results

    def status(self):
        sessions = [
            {
                "session_id": sid,
                "username": entry.get("username"),
                "client_id": entry.get("client_id"),
                "login_status": entry.get("login_status", "online"),
            }
            for sid, entry in self.sessions.active()
        ]
        servers = {sid: ("HEALTHY" if srv.is_healthy() else "UNAVAILABLE")
                   for sid, srv in self.servers.items()}
        index = self._index()
        files = []
        for file_id, meta in sorted(index.items()):
            files.append({
                "file_id": file_id,
                "replicas": self._replica_status(meta.get("owner", ""), file_id),
            })
        return {
            "active_sessions": sessions,
            "max_clients": self.max_clients,
            "servers": servers,
            "files": files,
        }
