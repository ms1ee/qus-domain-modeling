"""Proxy server: the single entry point between clients and storage servers.

The proxy authenticates users, enforces permissions, serializes writers with
file locks, records operation queue files in temp/, keeps the file index and
drives replication, health checks and recovery.
"""

import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs.config import ensure_default_configs, load_system_config, load_users
from distributed_fs.errors import FSError, LockBusy
from distributed_fs.locks import FileLock
from distributed_fs.logger import OperationLogger
from distributed_fs.metadata import LEVELS, MetadataStore
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_layout,
    write_json,
)
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageManager, sha256_bytes

BUSY_MESSAGE = "File is being written by another process, please retry later."
INVALID_CHARS = set('/\\:*?"<>|')
FILE_OPERATIONS = ("READ_FILE", "WRITE_FILE", "DELETE_FILE")


class FileContent(str):
    """File text returned by the proxy, carrying its identifier and version."""

    def __new__(cls, text, file_id="", version=0):
        obj = super().__new__(cls, text)
        obj.file_id = file_id
        obj.version = version
        return obj


def validate_name(name):
    if not isinstance(name, str) or not name or name in (".", ".."):
        raise FSError("Invalid file name.")
    if any(ch in INVALID_CHARS or ord(ch) < 32 for ch in name):
        raise FSError("Invalid file name.")
    if len(name) > 200:
        raise FSError("File name is too long.")
    return name


class Proxy:
    def __init__(self):
        ensure_layout()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))
        self.servers = list(self.system_config.get("storage_servers", ["server1", "server2"]))
        self.logger = OperationLogger()
        self.sessions = SessionStore(self.max_clients, self.timeout)
        self.meta = MetadataStore(self.timeout)
        self.storage = StorageManager(self.servers)

    # ------------------------------------------------------------------ helpers
    @contextmanager
    def _audited(self, user, operation, target):
        """Record failures of an operation in the operation log."""
        try:
            yield
        except FSError as exc:
            self.logger.log(user, operation, target, "FAILURE", exc.message)
            raise

    def _session(self, session_id):
        entry = self.sessions.get(session_id) if session_id else None
        if entry is None:
            raise FSError("Not logged in. Please use: login <username> <password>")
        return entry

    def _enqueue(self, entry, operation, target):
        """Write an operation queue file into temp/ (kept after completion)."""
        name = f"queue_{time.time_ns()}_client{entry['client_id']}_{operation}.json"
        write_json(
            os.path.join(TEMP_DIR, name),
            {
                "client_id": entry["client_id"],
                "username": entry["username"],
                "pid": os.getpid(),
                "request_timestamp": time.time(),
                "operation": operation,
                "target": target,
                "status": "queued",
            },
        )

    def _file_lock(self, file_id):
        return FileLock(f"file:{file_id}", self.timeout, wait=False, busy_message=BUSY_MESSAGE)

    def _resolve(self, user, name):
        file_id = self.meta.resolve(user, name)
        if file_id is None:
            raise FSError("File not found.")
        return file_id

    @staticmethod
    def _allowed(user, owner, level, operation):
        """Pure permission rule. Owners always have full access."""
        if user == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return operation in ("READ_FILE", "WRITE_FILE")
        if level == "readonly":
            return operation == "READ_FILE"
        return False  # private

    def _check(self, user, file_id, operation):
        rec = self.meta.get(file_id)
        if rec is None:
            raise FSError("File not found.")
        level = self.meta.permission(file_id)
        granted = self._allowed(user, rec["owner"], level, operation)
        self.logger.permission(user, operation, file_id, level, granted)
        if not granted:
            raise FSError("Permission denied.")
        return rec

    def _recover(self, file_id, rec):
        """Repair damaged replicas. Skipped while a writer holds the file."""
        try:
            with self._file_lock(file_id):
                repaired = self.storage.recover(rec["owner"], file_id, rec["sha256"])
        except LockBusy:
            return []
        if repaired:
            self.logger.log("system", "RECOVERY", file_id, "SUCCESS", f"repaired={','.join(repaired)}")
        return repaired

    # ---------------------------------------------------------- session control
    def login(self, username, password):
        users = load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            self.logger.log(username, "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        entry = self.sessions.register(username)
        if entry is None:
            self.logger.log(username, "LOGIN_FAILED", "-", "FAILURE", "maximum clients reached")
            raise FSError("Maximum number of clients reached.")
        self.logger.log(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client_id={entry['client_id']}")
        return {
            "session_id": entry["session_id"],
            "client_id": entry["client_id"],
            "username": username,
        }

    def logout(self, session_id):
        entry = self._session(session_id)
        self.sessions.remove(session_id)
        self.logger.log(entry["username"], "LOGOUT", "-", "SUCCESS", f"client_id={entry['client_id']}")
        return entry["username"]

    # ------------------------------------------------------------- file access
    def create_file(self, session_id, file_name, permission="private"):
        entry = self._session(session_id)
        user = entry["username"]
        name = validate_name(file_name)
        level = str(permission).lower()
        file_id = f"{user}_{name}"
        with self._audited(user, "CREATE_FILE", file_id):
            if level not in LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            self._enqueue(entry, "CREATE_FILE", file_id)
            with self._file_lock(file_id):
                if self.meta.get(file_id) is not None:
                    raise FSError("File already exists.")
                data = b""
                written = self.storage.write(user, file_id, data)
                now = time.time()
                record = {
                    "owner": user,
                    "name": name,
                    "size": 0,
                    "sha256": sha256_bytes(data),
                    "version": 1,
                    "created": now,
                    "modified": now,
                    "replicas": written,
                }
                self.meta.create(file_id, record, level)
        self.logger.log(user, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")
        return file_id

    def read_file(self, session_id, file_name):
        entry = self._session(session_id)
        user = entry["username"]
        name = validate_name(file_name)
        with self._audited(user, "READ_FILE", name):
            self._enqueue(entry, "READ_FILE", name)
            file_id = self._resolve(user, name)
            rec = self._check(user, file_id, "READ_FILE")
            self._recover(file_id, rec)
            data = self.storage.read_good(rec["owner"], file_id, rec["sha256"])
            if data is None:
                raise FSError("File data is unavailable: no intact replica found.")
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                raise FSError("File is not a valid text file.")
        self.logger.log(user, "READ_FILE", file_id, "SUCCESS", f"version={rec['version']}")
        return FileContent(text, file_id, rec["version"])

    def write_file(self, session_id, file_name, content):
        entry = self._session(session_id)
        user = entry["username"]
        name = validate_name(file_name)
        text = str(content)
        data = text.encode("utf-8")
        with self._audited(user, "WRITE_FILE", name):
            if len(data) > self.max_file_size:
                raise FSError(f"File too large. Limit is {self.max_file_size // 1024}KB.")
            self._enqueue(entry, "WRITE_FILE", name)
            file_id = self._resolve(user, name)
            self._check(user, file_id, "WRITE_FILE")
            with self._file_lock(file_id):
                rec = self.meta.get(file_id)
                if rec is None:
                    raise FSError("File not found.")
                written = self.storage.write(rec["owner"], file_id, data)
                new_rec = dict(rec)
                new_rec.update(
                    size=len(data),
                    sha256=sha256_bytes(data),
                    version=int(rec.get("version", 0)) + 1,
                    modified=time.time(),
                    replicas=written,
                )
                self.meta.update(file_id, new_rec)
        self.logger.log(user, "WRITE_FILE", file_id, "SUCCESS", f"version={new_rec['version']}")
        return FileContent(text, file_id, new_rec["version"])

    def delete_file(self, session_id, file_name):
        entry = self._session(session_id)
        user = entry["username"]
        name = validate_name(file_name)
        with self._audited(user, "DELETE_FILE", name):
            self._enqueue(entry, "DELETE_FILE", name)
            file_id = self._resolve(user, name)
            self._check(user, file_id, "DELETE_FILE")
            with self._file_lock(file_id):
                rec = self.meta.get(file_id)
                if rec is None:
                    raise FSError("File not found.")
                self.storage.delete(rec["owner"], file_id)
                self.meta.remove(file_id)
        self.logger.log(user, "DELETE_FILE", file_id, "SUCCESS", "-")
        return file_id

    def check_access(self, session_id, file_name, operation="READ_FILE"):
        """Verify permission for a file and return {"file_id", "version"}.

        Used by clients to validate cache hits without fetching content.
        """
        entry = self._session(session_id)
        user = entry["username"]
        name = validate_name(file_name)
        if operation not in FILE_OPERATIONS:
            raise FSError("Unsupported operation.")
        with self._audited(user, operation, name):
            file_id = self._resolve(user, name)
            rec = self._check(user, file_id, operation)
        return {"file_id": file_id, "version": rec["version"]}

    def search_files(self, session_id, keyword):
        entry = self._session(session_id)
        user = entry["username"]
        key = str(keyword).strip().lower()
        if not key:
            raise FSError("Search keyword is required.")
        distribution = self.storage.scan()
        results = []
        for file_id, rec in sorted(self.meta.all_files().items()):
            if key not in file_id.lower():
                continue
            level = self.meta.permission(file_id)
            if not self._allowed(user, rec.get("owner"), level, "READ_FILE"):
                continue
            results.append(
                {
                    "file_id": file_id,
                    "owner": rec.get("owner"),
                    "name": rec.get("name"),
                    "permission": level,
                    "size": rec.get("size", 0),
                    "locations": distribution.get(file_id, []),
                }
            )
        self.logger.log(user, "SEARCH", key, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        entry = self._session(session_id)
        user = entry["username"]
        owner = owner or user
        distribution = self.storage.scan()
        results = []
        for file_id, rec in sorted(self.meta.all_files().items()):
            if rec.get("owner") != owner:
                continue
            level = self.meta.permission(file_id)
            if not self._allowed(user, owner, level, "READ_FILE"):
                continue
            locations = distribution.get(file_id, [])
            results.append(
                {
                    "file_id": file_id,
                    "name": rec.get("name"),
                    "permission": level,
                    "size": rec.get("size", 0),
                    "version": rec.get("version", 0),
                    "locations": locations,
                    "replica_status": f"{len(locations)}/{len(self.servers)}",
                }
            )
        self.logger.log(user, "LIST_FILES", owner, "SUCCESS", f"count={len(results)}")
        return results

    # ---------------------------------------------------- integrity and status
    def integrity_check(self):
        report = []
        for file_id, rec in sorted(self.meta.all_files().items()):
            owner = rec.get("owner")
            expected = rec.get("sha256")
            states = self.storage.replica_states(owner, file_id, expected)
            repaired = []
            if any(state != "ok" for state in states.values()):
                repaired = self._recover(file_id, rec)
                if repaired:
                    states = self.storage.replica_states(owner, file_id, expected)
            if all(state == "ok" for state in states.values()):
                status = "RECOVERED" if repaired else "CONSISTENT"
            else:
                status = "DAMAGED"
            report.append(
                {"file_id": file_id, "replicas": states, "status": status, "repaired": repaired}
            )
        issues = sum(1 for item in report if item["status"] == "DAMAGED")
        self.logger.log("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}, damaged={issues}")
        return report

    def status(self):
        distribution = self.storage.scan()
        health = self.storage.health()
        servers = []
        for server in self.servers:
            count = sum(1 for locations in distribution.values() if server in locations)
            servers.append({"name": server, "available": health.get(server, False), "files": count})
        files = [
            {"file_id": fid, "owner": rec.get("owner"), "locations": distribution.get(fid, [])}
            for fid, rec in sorted(self.meta.all_files().items())
        ]
        return {"clients": self.sessions.active(), "servers": servers, "files": files}

    def config(self):
        return dict(self.system_config)

    # ---------------------------------------------------------- administration
    def initialize(self):
        ensure_layout()
        ensure_default_configs()
        self.logger.log("system", "INIT", "-", "SUCCESS", "directory structure created")

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                path = os.path.join(base, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        self.meta.reset()
        ensure_layout()
        self.logger.log("system", "CLEANUP", "-", "SUCCESS", "user data removed")
