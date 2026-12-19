"""Proxy server: authentication, permission checks, locking, replication and cache validation."""
import os
import re
import shutil
import time
import uuid

from distributed_fs import config, paths
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import OperationLogger
from distributed_fs.metadata import FileMetadataStore
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.permissions import LEVELS, check_permission, is_allowed
from distributed_fs.session import SessionStore
from distributed_fs.storage import (
    STATUS_OK,
    StorageCluster,
    sha256_text,
)

BUSY_MESSAGE = "File is being written by another process, please retry later."
NOT_LOGGED_IN = "Not logged in. Please login first: login <username> <password>"
NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _remove_contents(directory):
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass


class Proxy:
    def __init__(self):
        config.ensure_layout()
        self.system_config = config.load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.max_clients = int(self.system_config["max_clients"])
        self.logger = OperationLogger()
        self.sessions = SessionStore(timeout=self.timeout)
        self.metadata = FileMetadataStore(timeout=self.timeout)
        self.queue = OperationQueue()
        self.cluster = StorageCluster.from_config(self.system_config)
        self._lock_owner = f"proxy-{os.getpid()}-{uuid.uuid4().hex[:8]}"

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        if not session_id:
            raise FSError(NOT_LOGGED_IN)
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError(NOT_LOGGED_IN)
        return session

    @staticmethod
    def _file_lock_name(file_id):
        return f"file_{file_id}"

    def _execute(self, session, operation, target, level, fn, lock_resource=None):
        """Run an operation with queue bookkeeping, optional file lock and logging."""
        user = session["username"]
        entry = self.queue.enqueue(session["client_id"], user, operation, target)
        lock = None
        try:
            if lock_resource is not None:
                lock = FileLock(lock_resource, self._lock_owner, self.timeout)
                if not lock.acquire(wait=0):
                    raise FSError(BUSY_MESSAGE)
            try:
                result = fn()
            finally:
                if lock is not None:
                    lock.release()
        except (FSError, OSError) as exc:
            message = str(exc) if isinstance(exc, FSError) else f"Storage error: {exc}"
            self.logger.log(user, operation, target, "FAILED", level, details=message)
            self.queue.complete(entry, "failed", message)
            raise FSError(message) from exc
        self.logger.log(user, operation, target, "SUCCESS", level)
        self.queue.complete(entry, "completed")
        return result

    @staticmethod
    def _resolve(user, file_name, meta):
        """Own file first; otherwise another user's file with the same name."""
        own_id = f"{user}_{file_name}"
        if own_id in meta:
            return own_id
        candidates = sorted(fid for fid, entry in meta.items() if entry.get("name") == file_name)
        if not candidates:
            raise FSError("File not found.")
        for fid in candidates:
            entry = meta[fid]
            if is_allowed(entry["level"], entry["owner"], user, "read"):
                return fid
        return candidates[0]

    def _lookup(self, user, file_name, action):
        """Resolve a file name and verify the permission for ``action``."""
        meta = self.metadata.snapshot()
        file_id = self._resolve(user, file_name, meta)
        entry = meta[file_id]
        if not check_permission(self.logger, user, action, file_id,
                                entry["owner"], entry["level"]):
            raise FSError("Permission denied.")
        return file_id, entry

    # ------------------------------------------------------------ session API
    def login(self, username, password, client_id):
        users = config.load_users()
        if username not in users or users[username] != password:
            self.logger.log(username, "LOGIN_FAILED", "-", "FAILED",
                            details="invalid credentials")
            raise FSError("Invalid username or password.")
        session_id = self.sessions.create(username, client_id, os.getpid(), self.max_clients)
        self.logger.log(username, "LOGIN_SUCCESS", "-", "SUCCESS", details=client_id)
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        self.logger.log(session["username"], "LOGOUT", "-", "SUCCESS",
                        details=session["client_id"])

    def status(self):
        located = self.cluster.scan()
        meta = self.metadata.snapshot()
        return {
            "active_clients": self.sessions.active(),
            "servers": self.cluster.health(),
            "files": [
                {
                    "file_id": fid,
                    "owner": entry["owner"],
                    "level": entry["level"],
                    "size": entry["size"],
                    "servers": sorted(located.get(fid, [])),
                }
                for fid, entry in sorted(meta.items())
            ],
        }

    # -------------------------------------------------------------- file API
    def create_file(self, session_id, file_name, level):
        session = self._session(session_id)
        user = session["username"]
        if not NAME_PATTERN.match(file_name or ""):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")
        if level not in LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = f"{user}_{file_name}"

        def fn():
            if file_id in self.metadata.snapshot():
                raise FSError("File already exists.")
            written = self.cluster.write_replicas(user, file_id, "")
            now = _now_iso()
            record = {
                "owner": user,
                "name": file_name,
                "level": level,
                "size": 0,
                "checksum": sha256_text(""),
                "created_at": now,
                "modified_at": now,
                "replicas": written,
            }

            def add(data):
                if file_id in data:
                    raise FSError("File already exists.")
                data[file_id] = record

            self.metadata.transact(add)
            return None

        return self._execute(session, "CREATE_FILE", file_id, level, fn,
                             lock_resource=self._file_lock_name(file_id))

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id, entry = self._lookup(user, file_name, "read")

        def fn():
            text, repaired = self.cluster.read_content(entry["owner"], file_id, entry["checksum"])
            for server_id in repaired:
                self.logger.log(user, "RECOVERY", file_id, "REPAIRED", entry["level"],
                                details=f"replica restored on {server_id}")
            return text

        return self._execute(session, "READ_FILE", file_id, entry["level"], fn)

    def get_version(self, session_id, file_name):
        """Return the current checksum of a readable file (used for cache validation)."""
        session = self._session(session_id)
        _, entry = self._lookup(session["username"], file_name, "read")
        return entry["checksum"]

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        if len(content.encode("utf-8")) > self.max_file_size:
            raise FSError("File exceeds the 500KB limit.")
        file_id, entry = self._lookup(user, file_name, "write")

        def fn():
            checksum = sha256_text(content)
            replicas = self.cluster.write_replicas(entry["owner"], file_id, content)

            def update(data):
                if file_id not in data:
                    raise FSError("File not found.")
                record = data[file_id]
                record["size"] = len(content.encode("utf-8"))
                record["checksum"] = checksum
                record["modified_at"] = _now_iso()
                record["replicas"] = replicas

            self.metadata.transact(update)
            return checksum

        return self._execute(session, "WRITE_FILE", file_id, entry["level"], fn,
                             lock_resource=self._file_lock_name(file_id))

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id, entry = self._lookup(user, file_name, "delete")

        def fn():
            def remove(data):
                if file_id not in data:
                    raise FSError("File not found.")
                return data.pop(file_id)

            record = self.metadata.transact(remove)
            self.cluster.delete_replicas(record["owner"], file_id)
            return None

        return self._execute(session, "DELETE_FILE", file_id, entry["level"], fn,
                             lock_resource=self._file_lock_name(file_id))

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        keyword_lower = keyword.lower()

        def fn():
            located = self.cluster.scan()
            meta = self.metadata.snapshot()
            results = []
            for fid, entry in sorted(meta.items()):
                if keyword_lower not in entry["name"].lower():
                    continue
                if not is_allowed(entry["level"], entry["owner"], user, "read"):
                    continue
                results.append({
                    "file_id": fid,
                    "owner": entry["owner"],
                    "name": entry["name"],
                    "level": entry["level"],
                    "servers": sorted(located.get(fid, [])),
                })
            return results

        return self._execute(session, "SEARCH_FILE", keyword, "-", fn)

    def list_files(self, session_id, target=None):
        session = self._session(session_id)
        user = session["username"]
        target = target or user

        def fn():
            located = self.cluster.scan()
            meta = self.metadata.snapshot()
            rows = []
            for fid, entry in sorted(meta.items()):
                if entry["owner"] != target:
                    continue
                if not is_allowed(entry["level"], entry["owner"], user, "read"):
                    continue
                rows.append({
                    "file_id": fid,
                    "name": entry["name"],
                    "owner": entry["owner"],
                    "level": entry["level"],
                    "size": entry["size"],
                    "servers": sorted(located.get(fid, [])),
                })
            return rows

        return self._execute(session, "LIST_FILES", target, "-", fn)

    def integrity_check(self, session_id):
        session = self._session(session_id)

        def fn():
            meta = self.metadata.snapshot()
            report = []
            for fid, entry in sorted(meta.items()):
                results = self.cluster.inspect(entry["owner"], fid, entry["checksum"])
                statuses = {sid: status for sid, (status, _) in results.items()}
                ok_count = sum(1 for status in statuses.values() if status == STATUS_OK)
                repaired = []
                if 0 < ok_count < len(statuses):
                    repaired = self.cluster.recover(entry["owner"], fid, entry["checksum"], results)
                    for server_id in repaired:
                        self.logger.log(session["username"], "RECOVERY", fid, "REPAIRED",
                                        entry["level"], details=f"replica restored on {server_id}")
                if ok_count == len(statuses):
                    consistency = "CONSISTENT"
                elif ok_count == 0:
                    consistency = "LOST"
                elif repaired:
                    consistency = "RECOVERED"
                else:
                    consistency = "INCONSISTENT"
                report.append({
                    "file_id": fid,
                    "replicas": statuses,
                    "consistency": consistency,
                    "recovered_on": repaired,
                })
            return report

        return self._execute(session, "INTEGRITY_CHECK", "all", "-", fn)

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/ files."""
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _remove_contents(directory)
        self.metadata.transact(lambda data: data.clear())
        paths.ensure_base_dirs()
        self.logger.log("system", "CLEANUP", "-", "SUCCESS")
