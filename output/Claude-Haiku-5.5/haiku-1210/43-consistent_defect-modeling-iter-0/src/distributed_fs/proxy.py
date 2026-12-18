"""Proxy server: sessions, permission checks, replicated storage, locking and queues."""

import hashlib
import os
import shutil
from collections import Counter
from contextlib import contextmanager
from datetime import datetime

from distributed_fs.config import authenticate, load_system_config, load_users
from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock, remove_stale_locks
from distributed_fs.logger import OperationLogger
from distributed_fs.metadata import FileMetadataStore
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, TEMP_DIR, ensure_base_dirs
from distributed_fs.permissions import is_allowed, normalize_permission
from distributed_fs.protocol import (STATUS_ERROR, STATUS_OK, OperationQueue,
                                     make_request, make_response)
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageServer

BUSY_MESSAGE = "File is being written by another process. Please retry later."
NOT_LOGGED_IN_MESSAGE = "Not logged in. Please use the login command first."
DEFAULT_MAX_FILE_SIZE = 500 * 1024
INVALID_NAME_CHARS = '/\\:*?"<>|'


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _content_hash(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class Proxy:
    """Coordinates client requests with storage servers and the shared state."""

    def __init__(self):
        ensure_base_dirs()
        self.system_config = load_system_config()
        load_users()
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config.get("max_file_size", DEFAULT_MAX_FILE_SIZE))
        self.storage_servers = [StorageServer(name) for name in self.system_config["storage_servers"]]
        self.sessions = SessionManager(self.max_clients, self.operation_timeout)
        self.metadata = FileMetadataStore(self.operation_timeout)
        self.queue = OperationQueue(TEMP_DIR)
        self.logger = OperationLogger()
        self.ensure_storage()
        remove_stale_locks(self.operation_timeout)

    # ----- internal helpers -------------------------------------------------

    def ensure_storage(self):
        """Health-check storage servers and restore unavailable server directories."""
        for server in self.storage_servers:
            if server.restore_directory():
                self.logger.log("system", "STORAGE_RECOVERY", server.server_id, "RESTORED")

    def _require_session(self, session_id):
        session = self.sessions.get_session(session_id)
        if session is None:
            raise DFSError(NOT_LOGGED_IN_MESSAGE)
        return session

    @staticmethod
    def _validate_file_name(file_name):
        if (not file_name or file_name in (".", "..")
                or any(ch in file_name for ch in INVALID_NAME_CHARS)):
            raise DFSError("Invalid file name.")

    def _resolve(self, user_id, file_name):
        """Find the current user's file first, otherwise another user's file of that name."""
        files = self.metadata.snapshot()
        own = files.get(f"{user_id}_{file_name}")
        if own is not None and own.get("file_name") == file_name:
            return dict(own)
        matches = sorted((r for r in files.values() if r.get("file_name") == file_name),
                         key=lambda r: r["file_id"])
        if matches:
            return dict(matches[0])
        raise DFSError("File not found.")

    def _check_permission(self, user_id, record, action, operation):
        level = record["permission"]
        allowed = is_allowed(record["owner_id"], user_id, level, action)
        self.logger.log_permission_check(user_id, operation, record["file_id"], level, allowed)
        if not allowed:
            raise DFSError("Permission denied.")

    def _available_servers(self):
        return [server for server in self.storage_servers if server.is_available()]

    def _holders(self, owner_id, file_id):
        return [s.server_id for s in self.storage_servers if s.has_replica(owner_id, file_id)]

    def _distribution(self, record):
        owner_id, file_id = record["owner_id"], record["file_id"]
        result = {}
        for server in self.storage_servers:
            if not server.is_available():
                result[server.server_id] = "OFFLINE"
            elif server.has_replica(owner_id, file_id):
                result[server.server_id] = "OK"
            else:
                result[server.server_id] = "MISSING"
        return result

    def _describe(self, record):
        distribution = self._distribution(record)
        return {
            "file_id": record["file_id"],
            "file_name": record["file_name"],
            "owner_id": record["owner_id"],
            "permission": record["permission"],
            "size": record.get("size", 0),
            "created_at": record.get("created_at"),
            "distribution": distribution,
            "locations": [sid for sid, state in distribution.items() if state == "OK"],
        }

    @contextmanager
    def _write_lock(self, file_id):
        lock = FileLock(f"file_{file_id}", timeout=self.operation_timeout, wait=0.0)
        if not lock.acquire():
            raise DFSError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _run_queued(self, file_id, client_id, operation, func):
        """Run func while recording the request in the operation queue file."""
        request = make_request(client_id, operation, file_id)
        index = self.queue.enqueue(file_id, request)
        try:
            result = func()
        except DFSError as exc:
            self.queue.complete(file_id, index, make_response(STATUS_ERROR, str(exc)))
            raise
        except OSError as exc:
            message = f"Storage error: {exc}"
            self.queue.complete(file_id, index, make_response(STATUS_ERROR, message))
            raise DFSError(message) from exc
        self.queue.complete(file_id, index, make_response(STATUS_OK, "Completed"))
        return result

    def _audit(self, user_id, operation, target, func):
        try:
            result = func()
        except DFSError as exc:
            self.logger.log(user_id, operation, target, "FAILED", str(exc))
            raise
        except OSError as exc:
            message = f"Storage error: {exc}"
            self.logger.log(user_id, operation, target, "FAILED", message)
            raise DFSError(message) from exc
        self.logger.log(user_id, operation, target, "SUCCESS")
        return result

    def _repair_replicas(self, record, content):
        """Recreate missing replicas on available servers from a good copy."""
        owner_id, file_id = record["owner_id"], record["file_id"]
        restored = []
        for server in self.storage_servers:
            if server.is_available() and not server.has_replica(owner_id, file_id):
                server.write_replica(owner_id, file_id, content)
                restored.append(server.server_id)
        if restored:
            with self.metadata.transaction() as files:
                entry = files.get(file_id)
                if entry is not None:
                    entry["replicas"] = self._holders(owner_id, file_id)
            self.logger.log(record["owner_id"], "RECOVERY", file_id, "RESTORED",
                            f"servers={','.join(restored)}")

    def _read_with_recovery(self, record):
        self.ensure_storage()
        owner_id, file_id = record["owner_id"], record["file_id"]
        content = None
        for server in self.storage_servers:
            if server.has_replica(owner_id, file_id):
                content = server.read_replica(owner_id, file_id)
                break
        if content is None:
            raise DFSError("No available replica for this file.")
        self._repair_replicas(record, content)
        return content

    def _create_locked(self, user_id, file_id, level):
        self.ensure_storage()
        servers = self._available_servers()
        if not servers:
            raise DFSError("No storage server is available.")
        now = _now()
        with self.metadata.transaction() as files:
            if file_id in files:
                raise DFSError("File already exists.")
            for server in servers:
                server.write_replica(user_id, file_id, "")
            files[file_id] = {
                "file_id": file_id,
                "file_name": file_id[len(user_id) + 1:],
                "owner_id": user_id,
                "created_at": now,
                "modified_at": now,
                "size": 0,
                "permission": level,
                "replicas": [s.server_id for s in servers],
            }

    def _write_locked(self, record, content, size):
        self.ensure_storage()
        servers = self._available_servers()
        if not servers:
            raise DFSError("No storage server is available.")
        owner_id, file_id = record["owner_id"], record["file_id"]
        for server in servers:
            server.write_replica(owner_id, file_id, content)
        with self.metadata.transaction() as files:
            entry = files.get(file_id)
            if entry is None:
                raise DFSError("File not found.")
            entry["size"] = size
            entry["modified_at"] = _now()
            entry["replicas"] = self._holders(owner_id, file_id)

    def _delete_locked(self, record):
        owner_id, file_id = record["owner_id"], record["file_id"]
        for server in self.storage_servers:
            if server.is_available():
                server.delete_replica(owner_id, file_id)
        with self.metadata.transaction() as files:
            files.pop(file_id, None)

    def _check_record(self, record):
        """Verify the existence and content of every replica of one file; repair as needed."""
        owner_id, file_id = record["owner_id"], record["file_id"]
        size = int(record.get("size", 0))
        statuses = {}
        contents = {}
        for server in self.storage_servers:
            sid = server.server_id
            if not server.is_available():
                statuses[sid] = "SERVER_UNAVAILABLE"
            elif not server.has_replica(owner_id, file_id):
                statuses[sid] = "MISSING"
            else:
                contents[sid] = server.read_replica(owner_id, file_id)
                statuses[sid] = "OK"

        if not contents:
            return {"file_id": file_id, "file_name": record["file_name"],
                    "replicas": statuses, "consistent": False, "status": "LOST"}

        candidates = {sid: c for sid, c in contents.items()
                      if len(c.encode("utf-8")) == size} or contents
        counts = Counter(_content_hash(c) for c in candidates.values())
        best_hash = counts.most_common(1)[0][0]
        authoritative = next(c for c in candidates.values() if _content_hash(c) == best_hash)

        repaired = False
        for server in self.storage_servers:
            sid = server.server_id
            state = statuses[sid]
            if state == "SERVER_UNAVAILABLE":
                continue
            if state == "OK" and _content_hash(contents[sid]) == best_hash:
                continue
            server.write_replica(owner_id, file_id, authoritative)
            statuses[sid] = "RECOVERED"
            repaired = True

        if repaired:
            self.logger.log(owner_id, "RECOVERY", file_id, "RESTORED", "integrity check")

        good_states = ("OK", "RECOVERED")
        consistent = all(state in good_states for state in statuses.values())
        holders = [sid for sid, state in statuses.items() if state in good_states]
        with self.metadata.transaction() as files:
            entry = files.get(file_id)
            if entry is not None and entry.get("replicas") != holders:
                entry["replicas"] = holders

        return {"file_id": file_id, "file_name": record["file_name"],
                "replicas": statuses, "consistent": consistent,
                "status": "HEALTHY" if consistent else "DEGRADED"}

    # ----- session operations -----------------------------------------------

    def login(self, username, password):
        """Authenticate and create a session. Returns the session id."""
        if not authenticate(str(username), str(password)):
            self.logger.log(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise DFSError("Invalid username or password.")
        client_id = f"client_{os.getpid()}"
        try:
            session = self.sessions.create_session(client_id, username)
        except DFSError as exc:
            self.logger.log(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        self.logger.log(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                        f"session={session['session_id']}")
        return session["session_id"]

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.remove_session(session_id)
        remove_stale_locks(self.operation_timeout)
        self.logger.log(session["username"], "LOGOUT", "-", "SUCCESS")

    # ----- file operations --------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        self._validate_file_name(file_name)
        level = normalize_permission(permission)
        file_id = f"{user}_{file_name}"

        def operation():
            with self._write_lock(file_id):
                self._run_queued(file_id, session["client_id"], "CREATE_FILE",
                                 lambda: self._create_locked(user, file_id, level))
            return file_id

        return self._audit(user, "CREATE_FILE", file_id, operation)

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]

        def operation():
            record = self._resolve(user, file_name)
            self._check_permission(user, record, "read", "READ_FILE")
            return self._read_with_recovery(record)

        return self._audit(user, "READ_FILE", file_name, operation)

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        if not isinstance(content, str):
            content = str(content)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise DFSError(f"File exceeds the maximum size of {self.max_file_size // 1024}KB.")

        def operation():
            record = self._resolve(user, file_name)
            self._check_permission(user, record, "write", "WRITE_FILE")
            file_id = record["file_id"]
            with self._write_lock(file_id):
                self._run_queued(file_id, session["client_id"], "WRITE_FILE",
                                 lambda: self._write_locked(record, content, size))
            return None

        return self._audit(user, "WRITE_FILE", file_name, operation)

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]

        def operation():
            record = self._resolve(user, file_name)
            self._check_permission(user, record, "delete", "DELETE_FILE")
            file_id = record["file_id"]
            with self._write_lock(file_id):
                self._run_queued(file_id, session["client_id"], "DELETE_FILE",
                                 lambda: self._delete_locked(record))
            return None

        return self._audit(user, "DELETE_FILE", file_name, operation)

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        needle = str(keyword).lower()
        results = []
        for record in sorted(self.metadata.snapshot().values(), key=lambda r: r["file_id"]):
            if needle not in record["file_name"].lower():
                continue
            if not is_allowed(record["owner_id"], user, record["permission"], "read"):
                continue
            results.append(self._describe(record))
        self.logger.log(user, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner_id=None):
        session = self._require_session(session_id)
        user = session["username"]
        target = owner_id or user
        records = [r for r in self.metadata.snapshot().values()
                   if r["owner_id"] == target
                   and is_allowed(r["owner_id"], user, r["permission"], "read")]
        entries = [self._describe(r) for r in sorted(records, key=lambda r: r["file_id"])]
        self.logger.log(user, "LIST_FILES", target, "SUCCESS", f"count={len(entries)}")
        return entries

    def integrity_check(self, session_id):
        session = self._require_session(session_id)
        user = session["username"]
        self.ensure_storage()
        results = [self._check_record(r)
                   for r in sorted(self.metadata.snapshot().values(), key=lambda r: r["file_id"])]
        self.logger.log(user, "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(results)}")
        return results

    # ----- system operations ------------------------------------------------

    def status(self):
        files = sorted(self.metadata.snapshot().values(), key=lambda r: r["file_id"])
        servers = []
        for server in self.storage_servers:
            count = sum(1 for r in files if server.has_replica(r["owner_id"], r["file_id"]))
            servers.append({"server_id": server.server_id, "status": server.health_status(),
                            "directory": server.directory_path, "file_count": count})
        return {
            "active_sessions": len(self.sessions.active_sessions()),
            "max_clients": self.max_clients,
            "storage_servers": servers,
            "files": [{"file_id": r["file_id"], "owner_id": r["owner_id"],
                       "distribution": self._distribution(r)} for r in files],
        }

    def get_config(self):
        return {
            "storage_server_count": len(self.storage_servers),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }

    def init_system(self):
        ensure_base_dirs()
        load_system_config()
        load_users()
        self.ensure_storage()
        return "System initialized."

    def cleanup_system(self):
        """Delete contents of servers/, clients/ and logs/; config/ is preserved."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_base_dirs()
        self.ensure_storage()
        return "System cleaned up."
