"""Proxy server: sessions, permission checks, storage coordination and logging."""
import os
import shutil

from distributed_fs import op_queue
from distributed_fs.common import now_text, sha256_bytes
from distributed_fs.config import (
    VALID_PERMISSIONS,
    ensure_default_config,
    load_system_config,
    load_users,
)
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import OperationLogger
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.permissions import (
    DEFAULT_LEVEL,
    allowed,
    check,
    get_level,
    remove_level,
    set_level,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import OFFLINE, StorageManager

BUSY_MESSAGE = "File is being written by another process, retry later."
INVALID_CHARACTERS = set('/\\:*?"<>|')
MAX_NAME_LENGTH = 100


def validate_file_name(file_name):
    if (
        not file_name
        or len(file_name) > MAX_NAME_LENGTH
        or file_name in (".", "..")
        or file_name.strip() != file_name
        or any(ch in INVALID_CHARACTERS for ch in file_name)
    ):
        raise DFSError("Invalid file name.")


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_default_config()
        self.system_config = load_system_config()
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.status = "running"
        self.storage = StorageManager(self.system_config)
        self.sessions = SessionManager(self.operation_timeout)

    # ----- helpers ----------------------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise DFSError("Please login first.")
        record = self.sessions.get(session_id)
        if record is None:
            raise DFSError("Session is no longer valid. Please login again.")
        return record

    def _lock_file(self, file_id):
        lock = FileLock(f"file:{file_id}", self.operation_timeout)
        if not lock.acquire(wait_seconds=0.0):
            raise DFSError(BUSY_MESSAGE)
        return lock

    def _authorize(self, user, record, operation, log_operation):
        """Verify permission before an operation; returns the permission level."""
        file_id = record["file_id"]
        level = get_level(file_id) or DEFAULT_LEVEL
        if check(user, record["owner"], file_id, operation):
            return level
        OperationLogger.log(user, log_operation, file_id, "DENIED", level, "FAILED")
        raise DFSError("Permission denied.")

    def _visible(self, user, record):
        level = get_level(record["file_id"]) or DEFAULT_LEVEL
        return allowed(level, "read", user == record["owner"])

    def _describe(self, record):
        file_id = record["file_id"]
        return {
            "file_id": file_id,
            "file_name": record["file_name"],
            "owner": record["owner"],
            "size": record.get("size", 0),
            "permission": get_level(file_id) or DEFAULT_LEVEL,
            "replicas": sorted(record.get("replicas", [])),
        }

    def _commit(self, owner, file_id, file_name, data, client_id, operation, created=None):
        """Write all replicas and update the metadata index, tracked by a queue file."""
        queue_path = op_queue.enqueue(client_id, operation, file_id)
        try:
            written = self.storage.write_replicas(owner, file_id, data)
            if not written:
                raise DFSError("No storage server is available.")
            now = now_text()
            record = {
                "file_id": file_id,
                "file_name": file_name,
                "owner": owner,
                "size": len(data),
                "sha256": sha256_bytes(data),
                "created": created or now,
                "modified": now,
                "replicas": sorted(written),
            }
            self.storage.update_index(lambda index: index.__setitem__(file_id, record))
        except DFSError as error:
            op_queue.mark_done(queue_path, "failed", error.message)
            raise
        except OSError as error:
            op_queue.mark_done(queue_path, "failed", str(error))
            raise DFSError(f"Storage error: {error}") from error
        op_queue.mark_done(queue_path, "completed", "success")
        return record

    def maintain(self):
        """Run health monitoring and automatic recovery of replicas."""
        return self.storage.maintain()

    # ----- session operations -----------------------------------------------
    def login(self, username, password):
        users = load_users()
        if not username or users.get(username) != password:
            OperationLogger.log(username or "-", "LOGIN_FAILED", result="FAILED")
            raise DFSError("Invalid username or password.")
        session_id = self.sessions.create(username, self.max_clients)
        OperationLogger.log(username, "LOGIN_SUCCESS", result="SUCCESS")
        return session_id

    def logout(self, session_id):
        record = self.sessions.remove(session_id)
        if record is None:
            return False
        OperationLogger.log(record.get("username"), "LOGOUT", result="SUCCESS")
        return True

    # ----- file operations --------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if permission not in VALID_PERMISSIONS:
            raise DFSError("Invalid permission. Use full, writable, readonly or private.")
        self.maintain()
        file_id = f"{user}_{file_name}"
        lock = self._lock_file(file_id)
        try:
            if self.storage.get_record(file_id) is not None:
                raise DFSError("File already exists.")
            self._commit(user, file_id, file_name, b"", session["client_id"], "CREATE_FILE")
            set_level(file_id, permission)
        except DFSError as error:
            OperationLogger.log(user, "CREATE_FILE", file_id, f"FAILED: {error.message}", permission, "-")
            raise
        finally:
            lock.release()
        OperationLogger.log(user, "CREATE_FILE", file_id, "SUCCESS", permission, "PASSED")
        return file_id

    def read_file(self, session_id, file_name):
        user = self._session(session_id)["username"]
        self.maintain()
        record = self.storage.lookup(user, file_name)
        if record is None:
            raise DFSError("File not found.")
        level = self._authorize(user, record, "read", "READ_FILE")
        data = self.storage.read_bytes(record)
        OperationLogger.log(user, "READ_FILE", record["file_id"], "SUCCESS", level, "PASSED")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        self.maintain()
        record = self.storage.lookup(user, file_name)
        if record is None:
            raise DFSError("File not found.")
        level = self._authorize(user, record, "write", "WRITE_FILE")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise DFSError(f"File exceeds the size limit of {self.max_file_size // 1024}KB.")
        file_id = record["file_id"]
        lock = self._lock_file(file_id)
        try:
            self._commit(
                record["owner"],
                file_id,
                record["file_name"],
                data,
                session["client_id"],
                "WRITE_FILE",
                record.get("created"),
            )
        except DFSError as error:
            OperationLogger.log(user, "WRITE_FILE", file_id, f"FAILED: {error.message}", level, "-")
            raise
        finally:
            lock.release()
        OperationLogger.log(user, "WRITE_FILE", file_id, "SUCCESS", level, "PASSED")
        return file_id

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        self.maintain()
        record = self.storage.lookup(user, file_name)
        if record is None:
            raise DFSError("File not found.")
        level = self._authorize(user, record, "delete", "DELETE_FILE")
        file_id = record["file_id"]
        lock = self._lock_file(file_id)
        queue_path = op_queue.enqueue(session["client_id"], "DELETE_FILE", file_id)
        try:
            self.storage.delete_replicas(record)
            self.storage.update_index(lambda index: index.pop(file_id, None))
            remove_level(file_id)
        except DFSError as error:
            op_queue.mark_done(queue_path, "failed", error.message)
            OperationLogger.log(user, "DELETE_FILE", file_id, f"FAILED: {error.message}", level, "-")
            raise
        finally:
            lock.release()
        op_queue.mark_done(queue_path, "completed", "success")
        OperationLogger.log(user, "DELETE_FILE", file_id, "SUCCESS", level, "PASSED")
        return file_id

    def search(self, session_id, keyword):
        user = self._session(session_id)["username"]
        self.maintain()
        needle = keyword.lower()
        results = []
        for record in self.storage.list_records():
            if needle in record["file_name"].lower() and self._visible(user, record):
                results.append(self._describe(record))
        OperationLogger.log(user, "SEARCH_FILES", keyword, f"SUCCESS: {len(results)} matches")
        return results

    def list_files(self, session_id, owner=None):
        user = self._session(session_id)["username"]
        self.maintain()
        target = owner or user
        return [
            self._describe(record)
            for record in self.storage.list_records()
            if record["owner"] == target and self._visible(user, record)
        ]

    def integrity(self, session_id):
        self._session(session_id)
        self.maintain()

        def _check(index):
            rows = []
            for file_id in sorted(index):
                record = index[file_id]
                before = self.storage.inspect(record, verify=True)
                repaired = self.storage.repair(record, dict(before))
                rows.append({
                    "file_id": file_id,
                    "statuses": before,
                    "repaired": repaired,
                    "consistent": all(state == "consistent" for state in before.values()),
                    "replicas": sorted(record.get("replicas", [])),
                })
            return rows

        rows = self.storage.update_index(_check)
        OperationLogger.log("-", "INTEGRITY_CHECK", result=f"SUCCESS: {len(rows)} files")
        return rows

    # ----- system operations ------------------------------------------------
    def system_status(self):
        health = self.storage.health_status()
        self.maintain()
        records = self.storage.list_records()
        distribution = {name: [] for name in self.storage.server_names}
        for record in records:
            for server in record.get("replicas", []):
                distribution.setdefault(server, []).append(record["file_id"])
        servers = {
            name: {
                "health": health.get(name, OFFLINE),
                "file_count": len(distribution.get(name, [])),
            }
            for name in self.storage.server_names
        }
        return {
            "proxy_status": self.status,
            "max_clients": self.max_clients,
            "clients": self.sessions.list_active(),
            "servers": servers,
            "distribution": {name: sorted(files) for name, files in distribution.items()},
            "total_files": len(records),
        }

    def get_config(self):
        return {
            "storage_servers": list(self.storage.server_names),
            "storage_server_count": len(self.storage.server_names),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
            "max_file_size": self.max_file_size,
        }

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); configuration is kept."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_base_dirs()
        OperationLogger.log("-", "CLEANUP", result="SUCCESS")
