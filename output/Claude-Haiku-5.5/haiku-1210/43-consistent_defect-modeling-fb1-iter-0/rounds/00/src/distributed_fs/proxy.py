"""Proxy server: authentication, sessions, permission checks and coordination
of the storage servers. All file operations are verified against the session."""

import os
import shutil
from datetime import datetime

from distributed_fs import permissions as perms
from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    MAX_FILE_BYTES,
    QUEUE_PREFIX,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_directories,
    initialize_system,
    valid_file_name,
)
from distributed_fs.errors import FileBusyError, FSError, PermissionDenied
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_event
from distributed_fs.metadata import MetadataStore
from distributed_fs.opqueue import OperationQueue
from distributed_fs.sessions import SessionStore, UserStore
from distributed_fs.storage import StorageManager, sha256_hex

SYSTEM_USER = "system"
BUSY_MESSAGE = "File is being written by another process, please retry later."
NOT_FOUND_MESSAGE = "File not found."


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _clear_directory(path):
    """Delete all entries inside path, keeping path itself."""
    if not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                os.remove(full)
        except OSError:
            pass


class Proxy:
    def __init__(self):
        cfg = initialize_system()
        self.config = cfg
        self.system_config = {
            "cache_size": cfg["cache_capacity"],
            "max_clients": cfg["max_clients"],
            "operation_timeout": cfg["operation_timeout"],
            "storage_servers": list(cfg["storage_servers"]),
            "replication_factor": cfg["replication_factor"],
        }
        self.operation_timeout = cfg["operation_timeout"]
        self.users = UserStore()
        self.sessions = SessionStore(cfg["max_clients"], self.operation_timeout)
        self.meta = MetadataStore(self.operation_timeout)
        self.storage = StorageManager(cfg["storage_servers"])
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    @staticmethod
    def _validate_name(name):
        if not valid_file_name(name):
            raise FSError(
                "Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters)."
            )
        return name

    def _resolve(self, user, name):
        if not valid_file_name(name):
            raise FSError(NOT_FOUND_MESSAGE)
        file_id = self.meta.resolve(user, name)
        if file_id is None:
            raise FSError(NOT_FOUND_MESSAGE)
        rec = self.meta.get_file(file_id)
        if rec is None:
            raise FSError(NOT_FOUND_MESSAGE)
        return file_id, rec

    def _check(self, user, file_id, rec, operation):
        """Verify permission, record the verification in the log, and return the level."""
        level = self.meta.get_level(file_id)
        allowed = perms.is_allowed(level, rec["owner"], user, operation)
        log_event(
            user,
            "PERMISSION_CHECK",
            file_id,
            "granted" if allowed else "denied",
            permission=level,
            extra=f"requested={operation}",
        )
        if not allowed:
            raise PermissionDenied("Permission denied.")
        return level

    @staticmethod
    def _encode(content):
        try:
            data = content.encode("utf-8")
        except UnicodeEncodeError:
            raise FSError("Content must be valid UTF-8 text.")
        if len(data) > MAX_FILE_BYTES:
            raise FSError("File exceeds the 500KB size limit.")
        return data

    def _recover(self, file_id):
        """Repair unhealthy replicas of a file under the file lock. Returns replica statuses."""
        rec = self.meta.get_file(file_id)
        if rec is None:
            return {}
        owner, sha = rec["owner"], rec["sha256"]
        lock = FileLock(f"file_{file_id}", self.operation_timeout)
        if not lock.acquire(wait=5.0):
            return self.storage.check_replicas(owner, file_id, sha)
        try:
            rec = self.meta.get_file(file_id) or rec
            owner, sha = rec["owner"], rec["sha256"]
            statuses = self.storage.check_replicas(owner, file_id, sha)
            if all(st == "ok" for st in statuses.values()):
                return statuses
            repaired = self.storage.repair(owner, file_id, sha)
            statuses = self.storage.check_replicas(owner, file_id, sha)
            healthy = [s for s in self.storage.server_names if statuses.get(s) == "ok"]
            if healthy:

                def _set_replicas(files, levels):
                    if file_id in files:
                        files[file_id]["replicas"] = healthy

                try:
                    self.meta.mutate(_set_replicas)
                except FSError:
                    pass
            recovered = all(st == "ok" for st in statuses.values())
            log_event(
                SYSTEM_USER,
                "REPLICA_RECOVERY",
                file_id,
                "recovered" if recovered else "unrecovered",
                extra=f"repaired={','.join(repaired) or '-'}",
            )
            return statuses
        finally:
            lock.release()

    def _read_bytes(self, file_id, rec):
        owner, sha = rec["owner"], rec["sha256"]
        statuses = self.storage.check_replicas(owner, file_id, sha)
        if not all(st == "ok" for st in statuses.values()):
            self._recover(file_id)
        data = self.storage.read_valid(owner, file_id, sha)
        if data is None:
            raise FSError("File data is unavailable on all storage servers.")
        return data

    # ---------------------------------------------------------- session control

    def login(self, username, password, client_id=None):
        """Authenticate and create a session. Returns the session dictionary."""
        if not self.users.authenticate(username, password):
            log_event(username or "-", "LOGIN_FAILURE", "-", "invalid credentials")
            raise FSError("Login failed: invalid username or password.")
        client_id = client_id or f"client_{os.getpid()}"
        try:
            session = self.sessions.login(username, client_id)
        except FSError as exc:
            log_event(username, "LOGIN_FAILURE", "-", exc.message)
            raise
        log_event(username, "LOGIN_SUCCESS", "-", "success", extra=f"client={client_id}")
        return session

    def logout(self, session_id):
        session = self.sessions.logout(session_id)
        if session is not None:
            log_event(session["username"], "LOGOUT", "-", "success")
            return True
        return False

    # ----------------------------------------------------------- file commands

    def create_file(self, session_id, file_name, permission):
        sess = self._session(session_id)
        user = sess["username"]
        name = self._validate_name(file_name)
        level = perms.normalize_level(permission)
        if level is None:
            raise FSError("Invalid permission. Use shared, writable, readonly or private.")
        file_id = f"{user}_{name}"
        data = b""

        def _create(files, levels):
            if file_id in files:
                raise FSError("File already exists.")
            replicas = self.storage.write_replicas(user, file_id, data)
            now = _now()
            files[file_id] = {
                "owner": user,
                "name": name,
                "created_at": now,
                "updated_at": now,
                "size": 0,
                "sha256": sha256_hex(data),
                "replicas": replicas,
            }
            levels[file_id] = level
            return file_id

        try:
            self.meta.mutate(_create)
        except FSError as exc:
            log_event(user, "CREATE_FILE", file_id, f"failed: {exc.message}", permission=level)
            raise
        log_event(user, "CREATE_FILE", file_id, "success", permission=level)
        return file_id

    def read_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]
        file_id, rec = self._resolve(user, file_name)
        level = self._check(user, file_id, rec, perms.READ)
        data = self._read_bytes(file_id, rec)
        log_event(user, "READ_FILE", file_id, "success", permission=level)
        return data.decode("utf-8", errors="replace")

    def file_checksum(self, session_id, file_name):
        """Return the current checksum of a file the user may read (used for cache validation)."""
        sess = self._session(session_id)
        user = sess["username"]
        file_id, rec = self._resolve(user, file_name)
        self._check(user, file_id, rec, perms.READ)
        return rec["sha256"]

    def write_file(self, session_id, file_name, content):
        sess = self._session(session_id)
        user = sess["username"]
        file_id, rec = self._resolve(user, file_name)
        level = self._check(user, file_id, rec, perms.WRITE)
        data = self._encode(content)
        lock = FileLock(f"file_{file_id}", self.operation_timeout)
        if not lock.acquire(wait=0.0):
            log_event(user, "WRITE_FILE", file_id, "busy", permission=level)
            raise FileBusyError(BUSY_MESSAGE)
        entry_id = None
        try:
            entry_id = self.queue.enqueue(file_id, sess["client_id"], "WRITE")
            owner = rec["owner"]
            replicas = self.storage.write_replicas(owner, file_id, data)
            sha = sha256_hex(data)

            def _update(files, levels):
                if file_id not in files:
                    raise FSError(NOT_FOUND_MESSAGE)
                files[file_id].update(
                    size=len(data), sha256=sha, replicas=replicas, updated_at=_now()
                )

            self.meta.mutate(_update)
            self.queue.complete(file_id, entry_id, "done")
        except FSError as exc:
            if entry_id is not None:
                self.queue.complete(file_id, entry_id, "failed")
            log_event(user, "WRITE_FILE", file_id, f"failed: {exc.message}", permission=level)
            raise
        finally:
            lock.release()
        log_event(user, "WRITE_FILE", file_id, "success", permission=level, extra=f"size={len(data)}")
        return sha

    def delete_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]
        file_id, rec = self._resolve(user, file_name)
        level = self._check(user, file_id, rec, perms.DELETE)
        lock = FileLock(f"file_{file_id}", self.operation_timeout)
        if not lock.acquire(wait=0.0):
            log_event(user, "DELETE_FILE", file_id, "busy", permission=level)
            raise FileBusyError(BUSY_MESSAGE)
        entry_id = None
        try:
            entry_id = self.queue.enqueue(file_id, sess["client_id"], "DELETE")
            self.storage.remove_replicas(rec["owner"], file_id)

            def _remove(files, levels):
                files.pop(file_id, None)
                levels.pop(file_id, None)

            self.meta.mutate(_remove)
            self.queue.complete(file_id, entry_id, "done")
        except FSError as exc:
            if entry_id is not None:
                self.queue.complete(file_id, entry_id, "failed")
            log_event(user, "DELETE_FILE", file_id, f"failed: {exc.message}", permission=level)
            raise
        finally:
            lock.release()
        log_event(user, "DELETE_FILE", file_id, "success", permission=level)
        return file_id

    def search(self, session_id, keyword):
        """Search file names across all storage server locations (readable files only)."""
        sess = self._session(session_id)
        user = sess["username"]
        needle = keyword.lower()
        locations = {}
        for server, owner, file_id in self.storage.scan():
            entry = locations.setdefault(file_id, {"owner": owner, "servers": []})
            entry["servers"].append(server)
        files = self.meta.all_files()
        levels = self.meta.all_levels()
        results = []
        for file_id in sorted(locations):
            rec = files.get(file_id)
            if rec is None or needle not in rec["name"].lower():
                continue
            level = levels.get(file_id, perms.PRIVATE)
            if not perms.is_allowed(level, rec["owner"], user, perms.READ):
                continue
            results.append(
                {
                    "file_id": file_id,
                    "owner": rec["owner"],
                    "name": rec["name"],
                    "permission": level,
                    "size": rec["size"],
                    "replicas": sorted(locations[file_id]["servers"]),
                }
            )
        log_event(user, "SEARCH", keyword, f"{len(results)} matches")
        return results

    def list_files(self, session_id, owner=None):
        """List files of a user (default: current user) with their distribution status."""
        sess = self._session(session_id)
        user = sess["username"]
        target = owner or user
        files = self.meta.all_files()
        levels = self.meta.all_levels()
        results = []
        for file_id in sorted(files):
            rec = files[file_id]
            if rec.get("owner") != target:
                continue
            level = levels.get(file_id, perms.PRIVATE)
            if not perms.is_allowed(level, rec["owner"], user, perms.READ):
                continue
            statuses = self.storage.check_replicas(rec["owner"], file_id, rec["sha256"])
            distribution = " ".join(f"{s}:{st}" for s, st in sorted(statuses.items()))
            results.append(
                {
                    "file_id": file_id,
                    "name": rec["name"],
                    "owner": rec["owner"],
                    "permission": level,
                    "size": rec["size"],
                    "distribution": distribution,
                }
            )
        log_event(user, "LIST_FILES", target, f"{len(results)} files")
        return results

    # ----------------------------------------------------------- system commands

    def integrity_check(self):
        """Verify every file on every replica; repair when possible."""
        report = []
        for file_id, rec in sorted(self.meta.all_files().items()):
            statuses = self.storage.check_replicas(rec["owner"], file_id, rec["sha256"])
            if all(st == "ok" for st in statuses.values()):
                result = "consistent"
            else:
                statuses = self._recover(file_id)
                result = "repaired" if all(st == "ok" for st in statuses.values()) else "unrecoverable"
            report.append(
                {
                    "file_id": file_id,
                    "owner": rec["owner"],
                    "name": rec["name"],
                    "replicas": statuses,
                    "result": result,
                }
            )
        log_event(SYSTEM_USER, "INTEGRITY_CHECK", "-", f"checked {len(report)} files")
        return report

    def status(self):
        servers = {
            s: ("healthy" if self.storage.is_healthy(s) else "unavailable")
            for s in self.storage.server_names
        }
        distribution = {s: 0 for s in self.storage.server_names}
        for server, _owner, _file_id in self.storage.scan():
            distribution[server] += 1
        return {
            "servers": servers,
            "active_sessions": self.sessions.count(),
            "max_clients": self.system_config["max_clients"],
            "file_distribution": distribution,
            "total_files": len(self.meta.all_files()),
        }

    def cleanup(self):
        """Delete all user data: servers/, clients/ and logs/ contents, file metadata and queues.
        Configuration files in config/ (system and users) are preserved."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        if os.path.isdir(TEMP_DIR):
            for name in os.listdir(TEMP_DIR):
                if name.startswith(QUEUE_PREFIX):
                    try:
                        os.remove(os.path.join(TEMP_DIR, name))
                    except OSError:
                        pass
        self.meta.mutate(lambda files, levels: (files.clear(), levels.clear()))
        ensure_directories(self.storage.server_names)
        log_event(SYSTEM_USER, "CLEANUP", "-", "success")
