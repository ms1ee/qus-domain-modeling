"""Proxy server: authentication, permission checks, locking and orchestration."""

import contextlib
import os
import shutil
import time

from distributed_fs import oplog, settings
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import FileLock, write_json
from distributed_fs.permissions import PermissionManager
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster


class Proxy:
    def __init__(self):
        settings.ensure_dirs()
        settings.ensure_default_configs()
        self.system_config = settings.load_system_config()
        self.operation_timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", settings.DEFAULT_SYSTEM_CONFIG["max_file_size"]))
        self.sessions = SessionManager(self.system_config)
        self.permissions = PermissionManager(self.system_config)
        self.storage = StorageCluster(self.system_config)

    # ----- helpers ----------------------------------------------------------

    @contextlib.contextmanager
    def _audited(self, user, operation, target, permission=None):
        try:
            yield
        except FSError as exc:
            oplog.log_operation(user, operation, target, "FAILED", permission=permission, detail=str(exc))
            raise

    def _user(self, session_id):
        record = self.sessions.get(session_id)
        if record is None:
            raise FSError("Please login first.")
        return record["username"]

    def _level(self, file_id):
        return self.permissions.get_level(file_id) or settings.DEFAULT_PERMISSION

    def _meta_or_raise(self, file_id):
        meta = self.storage.get_meta(file_id)
        if meta is None:
            raise FSError("File not found.")
        return meta

    def _require(self, user, owner, file_id, operation):
        level = self._level(file_id)
        allowed = PermissionManager.is_allowed(user, owner, level, operation)
        oplog.log_operation(
            user,
            "PERMISSION_CHECK",
            file_id,
            "GRANTED" if allowed else "DENIED",
            permission=level,
            detail=f"operation={operation}",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _lock_path(self, file_id):
        return os.path.join(settings.TEMP_DIR, f"{file_id}.lock")

    def _record_operation(self, session_id, user, operation, file_id):
        """Write an operation-queue record into temp/ (kept after completion)."""
        pid = os.getpid()
        record = {
            "client_id": f"client_{pid}",
            "session_id": session_id,
            "pid": pid,
            "user": user,
            "timestamp": time.time(),
            "operation": operation.upper(),
            "target": file_id,
            "status": "QUEUED",
        }
        path = os.path.join(settings.TEMP_DIR, f"queue_{time.time_ns()}_{pid}_{operation}.json")
        write_json(path, record)

    def _invalidate_caches(self, file_id):
        """Remove stale copies of a file from every client cache directory."""
        if not os.path.isdir(settings.CLIENTS_DIR):
            return
        for client_name in os.listdir(settings.CLIENTS_DIR):
            path = os.path.join(settings.CLIENTS_DIR, client_name, "cache", file_id)
            try:
                os.remove(path)
            except OSError:
                pass

    def _consistent(self, statuses):
        return len(statuses) == len(self.storage.servers) and all(v == "OK" for v in statuses.values())

    # ----- sessions ---------------------------------------------------------

    def login(self, username, password):
        """Authenticate and create a session; returns the session id."""
        users = settings.load_users()
        if username not in users:
            oplog.log_operation(username, "LOGIN_FAILED", None, "FAILED", detail="unknown user")
            raise FSError("User not found.")
        if users[username] != password:
            oplog.log_operation(username, "LOGIN_FAILED", None, "FAILED", detail="incorrect password")
            raise FSError("Incorrect password.")
        cache_dir = os.path.join(settings.CLIENTS_DIR, f"client_{os.getpid()}", "cache")
        try:
            session_id = self.sessions.register(username, os.getpid(), cache_dir)
        except FSError as exc:
            oplog.log_operation(username, "LOGIN_FAILED", None, "FAILED", detail=str(exc))
            raise
        oplog.log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        user = self._user(session_id)
        self.sessions.logout(session_id)
        oplog.log_operation(user, "LOGOUT", None, "SUCCESS")

    # ----- file resolution --------------------------------------------------

    def resolve_file(self, session_id, file_name):
        """Map a user-supplied name to a file identifier ``{owner}_{name}``.

        Order: exact identifier, then the current user's file, then another
        user's file with the same name.
        """
        user = self._user(session_id)
        meta_all = self.storage.all_meta()
        if file_name in meta_all:
            return file_name
        own = f"{user}_{file_name}"
        if own in meta_all:
            return own
        for file_id in sorted(meta_all):
            if meta_all[file_id].get("name") == file_name:
                return file_id
        raise FSError("File not found.")

    def check_access(self, session_id, file_name, operation):
        """Resolve a file and verify permission; returns the file identifier."""
        user = self._user(session_id)
        file_id = self.resolve_file(session_id, file_name)
        meta = self._meta_or_raise(file_id)
        self._require(user, meta["owner"], file_id, operation)
        return file_id

    # ----- file operations --------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        user = self._user(session_id)
        level = (permission or "").lower()
        with self._audited(user, "CREATE_FILE", file_name, level or None):
            if not settings.is_valid_file_name(file_name):
                raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")
            if level not in settings.PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            file_id = f"{user}_{file_name}"
            if self.storage.get_meta(file_id) is not None:
                raise FSError("File already exists.")
            lock = FileLock(self._lock_path(file_id), timeout=self.operation_timeout, blocking=False)
            if not lock.acquire():
                raise FSError("File is being written by another process, please retry later.")
            try:
                self._record_operation(session_id, user, "create", file_id)
                self.storage.store(file_id, user, file_name, b"", created=None)
            finally:
                lock.release()
            self.permissions.set_level(file_id, level)
            oplog.log_operation(user, "CREATE_FILE", file_id, "SUCCESS", permission=level)
        return file_id

    def read_file(self, session_id, file_name):
        """Return the text content of a file (used by the client on cache misses)."""
        user = self._user(session_id)
        file_id = self.resolve_file(session_id, file_name)
        meta = self._meta_or_raise(file_id)
        level = self._level(file_id)
        with self._audited(user, "READ_FILE", file_id, level):
            self._require(user, meta["owner"], file_id, "read")
            data = self.storage.read_content(file_id)
            oplog.log_operation(user, "READ_FILE", file_id, "SUCCESS", permission=level, detail="source=storage")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        """Write text content; returns the file identifier."""
        user = self._user(session_id)
        file_id = self.resolve_file(session_id, file_name)
        meta = self._meta_or_raise(file_id)
        level = self._level(file_id)
        with self._audited(user, "WRITE_FILE", file_id, level):
            self._require(user, meta["owner"], file_id, "write")
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise FSError(f"File exceeds the maximum size of {self.max_file_size // 1024}KB.")
            lock = FileLock(self._lock_path(file_id), timeout=self.operation_timeout, blocking=False)
            if not lock.acquire():
                raise FSError("File is being written by another process, please retry later.")
            try:
                self._record_operation(session_id, user, "write", file_id)
                self.storage.store(
                    file_id, meta["owner"], meta.get("name", file_id), data, created=meta.get("created")
                )
            finally:
                lock.release()
            self._invalidate_caches(file_id)
            oplog.log_operation(user, "WRITE_FILE", file_id, "SUCCESS", permission=level, detail=f"size={len(data)}")
        return file_id

    def delete_file(self, session_id, file_name):
        user = self._user(session_id)
        file_id = self.resolve_file(session_id, file_name)
        meta = self._meta_or_raise(file_id)
        level = self._level(file_id)
        with self._audited(user, "DELETE_FILE", file_id, level):
            self._require(user, meta["owner"], file_id, "delete")
            lock = FileLock(self._lock_path(file_id), timeout=self.operation_timeout, blocking=False)
            if not lock.acquire():
                raise FSError("File is being written by another process, please retry later.")
            try:
                self._record_operation(session_id, user, "delete", file_id)
                self.storage.delete_file(file_id)
            finally:
                lock.release()
            self.permissions.remove(file_id)
            self._invalidate_caches(file_id)
            oplog.log_operation(user, "DELETE_FILE", file_id, "SUCCESS", permission=level)
        return file_id

    def search(self, session_id, keyword):
        """Search metadata and all storage server locations; returns readable matches."""
        user = self._user(session_id)
        if not keyword:
            raise FSError("Usage: search <keyword>")
        needle = keyword.lower()
        on_disk = self.storage.search_servers(keyword)
        meta_all = self.storage.all_meta()
        results = []
        for file_id in sorted(meta_all):
            meta = meta_all[file_id]
            name = str(meta.get("name", ""))
            if needle not in file_id.lower() and needle not in name.lower() and file_id not in on_disk:
                continue
            level = self._level(file_id)
            if not PermissionManager.is_allowed(user, meta.get("owner"), level, "read"):
                continue
            results.append(
                {
                    "file_id": file_id,
                    "owner": meta.get("owner"),
                    "permission": level,
                    "locations": sorted(on_disk.get(file_id, [])),
                }
            )
        oplog.log_operation(user, "SEARCH", keyword, "SUCCESS", detail=f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        """List files of ``owner`` (default: current user) with replica status."""
        user = self._user(session_id)
        target = owner or user
        entries = []
        for file_id, meta in sorted(self.storage.all_meta().items()):
            if meta.get("owner") != target:
                continue
            level = self._level(file_id)
            if target != user and not PermissionManager.is_allowed(user, target, level, "read"):
                continue
            entries.append(
                {
                    "file_id": file_id,
                    "name": meta.get("name"),
                    "owner": target,
                    "permission": level,
                    "size": meta.get("size", 0),
                    "replicas": self.storage.replica_status(file_id),
                }
            )
        oplog.log_operation(user, "LIST_FILES", target, "SUCCESS", detail=f"files={len(entries)}")
        return entries

    def integrity(self, session_id):
        """Verify existence and checksums of all replicas, repairing as needed."""
        user = self._user(session_id)
        report = []
        for file_id, meta in sorted(self.storage.all_meta().items()):
            before = self.storage.replica_status(file_id)
            before_ok = self._consistent(before)
            messages = []
            if not before_ok:
                messages = self.storage.recover_file(file_id)
            after = self.storage.replica_status(file_id)
            report.append(
                {
                    "file_id": file_id,
                    "owner": meta.get("owner"),
                    "before": before,
                    "after": after,
                    "consistent": before_ok,
                    "repaired": (not before_ok) and self._consistent(after),
                    "messages": messages,
                }
            )
        oplog.log_operation(user, "INTEGRITY_CHECK", None, "SUCCESS", detail=f"files={len(report)}")
        return report

    def status(self):
        """System status: active clients, storage servers and file distribution."""
        files = {}
        for file_id, meta in sorted(self.storage.all_meta().items()):
            files[file_id] = {"owner": meta.get("owner"), "replicas": self.storage.replica_status(file_id)}
        return {
            "clients": self.sessions.active_sessions(),
            "servers": self.storage.server_status(),
            "files": files,
            "storage_used": self.storage.total_usage(),
        }

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for base in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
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
        settings.ensure_dirs()
        oplog.log_operation(None, "CLEANUP", None, "SUCCESS")
