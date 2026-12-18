"""Proxy server: coordinates sessions, permissions, locks, replicas and logs."""
import os
import shutil

from distributed_fs import permission as perm
from distributed_fs.config import ensure_config_files, load_system_config, load_users
from distributed_fs.errors import DFSError
from distributed_fs.file_lock import FileLock
from distributed_fs.logger import log_event
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.protocol import Request
from distributed_fs.session import SessionManager
from distributed_fs.storage import ReplicaManager

BUSY_MESSAGE = "File is being written by another process. Please retry later."
DEFAULT_PERMISSION = perm.WRITABLE


def _clear_directory(path):
    """Delete the contents of a directory but keep the directory itself."""
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass


class Proxy:
    """Proxy server between clients and storage servers."""

    def __init__(self):
        ensure_base_dirs()
        ensure_config_files()
        self.system_config = load_system_config()
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))
        self.operation_timeout = int(self.system_config.get("operation_timeout", 60))
        self.replicas = ReplicaManager()
        self.sessions = SessionManager(
            int(self.system_config.get("max_clients", 3)), self.operation_timeout
        )
        self.queue = OperationQueue()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _fid(owner, name):
        return f"{owner}_{name}"

    @staticmethod
    def _name_of(owner, file_id):
        prefix = owner + "_"
        return file_id[len(prefix):] if file_id.startswith(prefix) else file_id

    @staticmethod
    def _validate_name(name):
        if (
            not name
            or name in (".", "..")
            or "/" in name
            or "\\" in name
            or "\x00" in name
            or len(name) > 200
        ):
            raise DFSError("Invalid file name.")

    def _session(self, session_id):
        record = self.sessions.get(session_id)
        if record is None:
            raise DFSError("Not logged in. Please login first.")
        return record

    def _lock(self, file_id):
        return FileLock(f"file_{file_id}", timeout=self.operation_timeout)

    def _fail(self, user, operation, target, message):
        log_event(user, operation, target, f"FAILED: {message}")
        return DFSError(message)

    def _resolve(self, user, name):
        """Find the file a user refers to: own file first, then any other user's."""
        own = self._fid(user, name)
        if self.replicas.exists(user, own):
            return user, own
        for owner, file_id in sorted(self.replicas.all_files()):
            if owner != user and self._name_of(owner, file_id) == name:
                return owner, file_id
        raise DFSError("File not found.")

    def _locate(self, user, name, operation):
        try:
            return self._resolve(user, name)
        except DFSError as exc:
            raise self._fail(user, operation, name, str(exc))

    def _check_permission(self, user, owner, file_id, action, operation):
        level = perm.get_level(file_id)
        allowed = perm.is_allowed(owner, user, level, action)
        log_event(
            user,
            operation,
            file_id,
            "GRANTED" if allowed else "DENIED",
            permission=level,
            verified=allowed,
        )
        if not allowed:
            raise DFSError("Permission denied.")
        return level

    def _record(self, record, operation, file_id, status="COMPLETED"):
        request = Request(
            operation=operation,
            target_file=file_id,
            client_id=record.get("client_id", "unknown"),
            user_id=record.get("username", "unknown"),
        )
        self.queue.record(request, status)

    # ------------------------------------------------------------------
    # session management
    # ------------------------------------------------------------------
    def login(self, username, password, client_id=None):
        """Authenticate a user and return a session ID."""
        users = load_users()
        if username not in users or users[username] != password:
            log_event(username, "LOGIN_FAILED", "-", "FAILED: invalid credentials")
            raise DFSError("Invalid username or password.")
        try:
            session_id = self.sessions.login(username, client_id or f"client_{os.getpid()}")
        except DFSError as exc:
            log_event(username, "LOGIN_FAILED", "-", f"FAILED: {exc}")
            raise
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        record = self.sessions.logout(session_id)
        if record is None:
            raise DFSError("Not logged in.")
        log_event(record.get("username"), "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------------
    # file operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission=DEFAULT_PERMISSION):
        record = self._session(session_id)
        user = record["username"]
        self._validate_name(file_name)
        level = perm.normalize_level(permission)
        if level is None:
            raise self._fail(user, "CREATE_FILE", file_name, "Invalid permission. Use writable, readonly or private.")
        file_id = self._fid(user, file_name)
        lock = self._lock(file_id)
        if not lock.acquire(wait=0):
            raise self._fail(user, "CREATE_FILE", file_id, BUSY_MESSAGE)
        try:
            if self.replicas.exists(user, file_id):
                raise self._fail(user, "CREATE_FILE", file_id, "File already exists.")
            self.replicas.write(user, file_id, b"")
            perm.set_level(file_id, level)
        finally:
            lock.release()
        log_event(user, "CREATE_FILE", file_id, "SUCCESS", permission=level)
        self._record(record, "CREATE_FILE", file_id)

    def read_file(self, session_id, file_name):
        record = self._session(session_id)
        user = record["username"]
        self._validate_name(file_name)
        owner, file_id = self._locate(user, file_name, "READ_FILE")
        level = self._check_permission(user, owner, file_id, "read", "READ_FILE")
        lock = self._lock(file_id)
        if not lock.acquire(shared=True, wait=0):
            raise self._fail(user, "READ_FILE", file_id, BUSY_MESSAGE)
        try:
            data, recovered = self.replicas.read_synchronized(owner, file_id)
        except DFSError as exc:
            raise self._fail(user, "READ_FILE", file_id, str(exc))
        finally:
            lock.release()
        if recovered:
            log_event("system", "RECOVERY", file_id, f"RECOVERED: {', '.join(recovered)}")
        log_event(user, "READ_FILE", file_id, "SUCCESS", permission=level)
        self._record(record, "READ_FILE", file_id)
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        user = record["username"]
        self._validate_name(file_name)
        if not isinstance(content, str):
            content = str(content)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise self._fail(user, "WRITE_FILE", file_name, "File exceeds the 500KB size limit.")
        owner, file_id = self._locate(user, file_name, "WRITE_FILE")
        level = self._check_permission(user, owner, file_id, "write", "WRITE_FILE")
        lock = self._lock(file_id)
        if not lock.acquire(wait=0):
            raise self._fail(user, "WRITE_FILE", file_id, BUSY_MESSAGE)
        try:
            self.replicas.write(owner, file_id, data)
        except DFSError as exc:
            raise self._fail(user, "WRITE_FILE", file_id, str(exc))
        finally:
            lock.release()
        log_event(user, "WRITE_FILE", file_id, "SUCCESS", permission=level)
        self._record(record, "WRITE_FILE", file_id)

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        user = record["username"]
        self._validate_name(file_name)
        owner, file_id = self._locate(user, file_name, "DELETE_FILE")
        level = self._check_permission(user, owner, file_id, "delete", "DELETE_FILE")
        lock = self._lock(file_id)
        if not lock.acquire(wait=0):
            raise self._fail(user, "DELETE_FILE", file_id, BUSY_MESSAGE)
        try:
            self.replicas.remove(owner, file_id)
            perm.remove(file_id)
        finally:
            lock.release()
        log_event(user, "DELETE_FILE", file_id, "SUCCESS", permission=level)
        self._record(record, "DELETE_FILE", file_id)

    def search_files(self, session_id, keyword):
        """Search all storage server locations for file names containing keyword."""
        record = self._session(session_id)
        user = record["username"]
        needle = (keyword or "").lower()
        results = []
        for (owner, file_id), locations in sorted(self.replicas.all_files().items()):
            name = self._name_of(owner, file_id)
            if needle and needle not in name.lower():
                continue
            accessible = perm.is_allowed(owner, user, perm.get_level(file_id), "read")
            results.append({
                "file": name,
                "owner": owner,
                "locations": sorted(locations),
                "accessible": accessible,
            })
        log_event(user, "SEARCH_FILE", keyword or "*", f"FOUND {len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        """List the files of a user with their distribution status."""
        record = self._session(session_id)
        user = record["username"]
        target = owner or user
        entries = []
        for (file_owner, file_id), locations in sorted(self.replicas.all_files().items()):
            if file_owner != target:
                continue
            level = perm.get_level(file_id)
            if file_owner != user and not perm.is_allowed(file_owner, user, level, "read"):
                continue
            entries.append({
                "file": self._name_of(file_owner, file_id),
                "owner": file_owner,
                "permission": level,
                "size": self.replicas.size(file_owner, file_id),
                "locations": sorted(locations),
            })
        log_event(user, "LIST_FILES", target, f"COUNT {len(entries)}")
        return entries

    # ------------------------------------------------------------------
    # system operations
    # ------------------------------------------------------------------
    def status(self):
        """Return active session count, storage server health and file distribution."""
        distribution = {
            file_id: sorted(locations)
            for (_owner, file_id), locations in sorted(self.replicas.all_files().items())
        }
        return {
            "active_sessions": len(self.sessions.active_sessions()),
            "max_clients": int(self.system_config.get("max_clients", 3)),
            "storage_servers": self.replicas.health(),
            "file_distribution": distribution,
        }

    def integrity_check(self):
        """Verify existence and content consistency of every replica."""
        report = []
        for (owner, file_id), _locations in sorted(self.replicas.all_files().items()):
            info = self.replicas.inspect(owner, file_id)
            repaired = False
            if not info["consistent"]:
                try:
                    self.replicas.read_synchronized(owner, file_id)
                    info = self.replicas.inspect(owner, file_id)
                    repaired = info["consistent"]
                    log_event("system", "INTEGRITY_REPAIR", file_id, "REPAIRED" if repaired else "PARTIAL")
                except DFSError:
                    pass
            report.append({
                "file": file_id,
                "replicas": info["replicas"],
                "consistent": info["consistent"],
                "repaired": repaired,
            })
        log_event("system", "INTEGRITY_CHECK", "-", f"CHECKED {len(report)}")
        return report

    def init_system(self):
        ensure_base_dirs()
        ensure_config_files()
        log_event("system", "INIT", "-", "SUCCESS")

    def cleanup_system(self):
        """Delete all user data while keeping config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_base_dirs()
        perm.clear_all()
        log_event("system", "CLEANUP", "-", "SUCCESS")
