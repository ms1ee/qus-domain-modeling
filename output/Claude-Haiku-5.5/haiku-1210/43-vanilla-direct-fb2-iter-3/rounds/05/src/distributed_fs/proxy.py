"""Proxy server: coordinates authentication, sessions, permissions, storage."""
import shutil
import time
from contextlib import contextmanager

from distributed_fs.auth import UserStore
from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    ensure_layout,
    load_system_config,
)
from distributed_fs.errors import FSError
from distributed_fs.locking import named_lock
from distributed_fs.oplog import log_operation
from distributed_fs.op_queue import OperationQueue
from distributed_fs.permissions import PermissionManager
from distributed_fs.session import SessionRegistry
from distributed_fs.storage import MetadataStore, StorageCluster
from distributed_fs.utils import make_file_id, sha256_bytes, validate_file_name

FILE_BUSY_MESSAGE = "File is being written by another process. Please retry later."
NOT_LOGGED_IN = "Not logged in. Please login first."


class Proxy:
    """Single entry point used by clients for every operation."""

    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.operation_timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))
        self.users = UserStore()
        self.sessions = SessionRegistry(self.system_config["max_clients"])
        self.permissions = PermissionManager()
        self.metadata = MetadataStore()
        self.storage = StorageCluster(self.system_config["storage_servers"])

    # ------------------------------------------------------------------ helpers
    def _identity(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise FSError(NOT_LOGGED_IN)
        return info["username"], info["client_id"]

    def _file_lock(self, file_id):
        return named_lock(f"file_{file_id}", timeout=0.0,
                          busy_message=FILE_BUSY_MESSAGE,
                          stale_after=self.operation_timeout)

    @contextmanager
    def _audit(self, user, client_id, operation, target):
        record = {"detail": ""}
        try:
            yield record
        except FSError as exc:
            log_operation(user, client_id, operation, target, "FAILED", f"reason={exc}")
            raise
        log_operation(user, client_id, operation, target, "SUCCESS", record.get("detail", ""))

    @contextmanager
    def _queued(self, file_id, client_id, operation, user):
        queue = OperationQueue(file_id)
        entry_id = queue.enqueue(client_id, operation, user)
        status = "failed"
        try:
            yield
            status = "done"
        finally:
            queue.complete(entry_id, status)

    def _locate(self, user, file_name):
        """Resolve a name to the user's own file, or else another user's file."""
        records = self.metadata.all()
        own = make_file_id(user, file_name)
        if own in records:
            return own, records[own]
        matches = sorted(fid for fid, meta in records.items() if meta.get("name") == file_name)
        if not matches:
            raise FSError("File not found.")
        return matches[0], records[matches[0]]

    # ------------------------------------------------------------ session API
    def login(self, username, password):
        error = self.users.check(username, password)
        if error is not None:
            log_operation(username, None, "LOGIN_FAILED", None, "FAILED", f"reason={error}")
            raise FSError(error)
        try:
            session_id, client_id = self.sessions.create(username)
        except FSError as exc:
            log_operation(username, None, "LOGIN_FAILED", None, "FAILED", f"reason={exc}")
            raise
        log_operation(username, client_id, "LOGIN_SUCCESS", None, "SUCCESS")
        return session_id, client_id

    def logout(self, session_id):
        user, client_id = self._identity(session_id)
        self.sessions.remove(session_id)
        log_operation(user, client_id, "LOGOUT", None, "SUCCESS")

    # --------------------------------------------------------------- file API
    def create_file(self, session_id, file_name, permission):
        user, client_id = self._identity(session_id)
        with self._audit(user, client_id, "CREATE_FILE", file_name) as rec:
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use full, writable, readonly or private.")
            file_id = make_file_id(user, file_name)
            with self._file_lock(file_id):
                if self.metadata.get(file_id) is not None:
                    raise FSError("File already exists.")
                with self._queued(file_id, client_id, "CREATE_FILE", user):
                    replicas = self.storage.write(user, file_id, b"")
                    self.metadata.put(file_id, {
                        "owner": user,
                        "name": file_name,
                        "created": time.time(),
                        "modified": time.time(),
                        "size": 0,
                        "checksum": sha256_bytes(b""),
                        "replicas": replicas,
                    })
                    self.permissions.set_level(file_id, permission)
            rec["detail"] = f"permission={permission} replicas={','.join(replicas)}"

    def read_file(self, session_id, file_name):
        user, client_id = self._identity(session_id)
        with self._audit(user, client_id, "READ_FILE", file_name) as rec:
            validate_file_name(file_name)
            file_id, meta = self._locate(user, file_name)
            self.permissions.check(user, client_id, meta["owner"], file_id, "read")
            data, repaired = self.storage.read(meta["owner"], file_id, meta["checksum"])
            if repaired:
                log_operation(user, client_id, "RECOVER_REPLICA", file_id, "SUCCESS",
                              f"restored={','.join(repaired)}")
            rec["detail"] = f"size={len(data)}"
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        user, client_id = self._identity(session_id)
        with self._audit(user, client_id, "WRITE_FILE", file_name) as rec:
            validate_file_name(file_name)
            file_id, meta = self._locate(user, file_name)
            self.permissions.check(user, client_id, meta["owner"], file_id, "write")
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise FSError(f"File exceeds the {self.max_file_size // 1024}KB size limit.")
            with self._file_lock(file_id):
                with self._queued(file_id, client_id, "WRITE_FILE", user):
                    current = self.metadata.get(file_id)
                    if current is None:
                        raise FSError("File not found.")
                    replicas = self.storage.write(current["owner"], file_id, data)
                    updated = dict(current)
                    updated.update({
                        "size": len(data),
                        "checksum": sha256_bytes(data),
                        "replicas": replicas,
                        "modified": time.time(),
                    })
                    self.metadata.put(file_id, updated)
            rec["detail"] = f"size={len(data)} replicas={','.join(replicas)}"

    def delete_file(self, session_id, file_name):
        user, client_id = self._identity(session_id)
        with self._audit(user, client_id, "DELETE_FILE", file_name) as rec:
            validate_file_name(file_name)
            file_id, meta = self._locate(user, file_name)
            self.permissions.check(user, client_id, meta["owner"], file_id, "delete")
            with self._file_lock(file_id):
                with self._queued(file_id, client_id, "DELETE_FILE", user):
                    self.storage.delete(meta["owner"], file_id)
                    self.metadata.delete(file_id)
                    self.permissions.remove(file_id)
            rec["detail"] = f"owner={meta['owner']}"

    def search(self, session_id, keyword):
        user, client_id = self._identity(session_id)
        with self._audit(user, client_id, "SEARCH_FILE", keyword) as rec:
            needle = keyword.lower()
            results = []
            for file_id, meta in sorted(self.metadata.all().items()):
                if needle not in meta.get("name", "").lower():
                    continue
                if not self.permissions.allowed(user, meta["owner"], file_id, "read"):
                    continue
                servers = [name for name, ok in
                           self.storage.presence(meta["owner"], file_id).items() if ok]
                results.append({
                    "file_id": file_id,
                    "name": meta["name"],
                    "owner": meta["owner"],
                    "servers": servers,
                })
            rec["detail"] = f"matches={len(results)}"
        return results

    def list_files(self, session_id, username=None):
        user, client_id = self._identity(session_id)
        target = username or user
        with self._audit(user, client_id, "LIST_FILES", target) as rec:
            if target not in self.users.names():
                raise FSError("User not found.")
            rows = []
            for file_id, meta in sorted(self.metadata.all().items()):
                if meta.get("owner") != target:
                    continue
                if not self.permissions.allowed(user, target, file_id, "read"):
                    continue
                rows.append({
                    "file_id": file_id,
                    "name": meta.get("name"),
                    "owner": target,
                    "permission": self.permissions.get_level(file_id),
                    "size": meta.get("size", 0),
                    "servers": self.storage.presence(target, file_id),
                })
            rec["detail"] = f"files={len(rows)}"
        return rows

    # ------------------------------------------------------ system-level API
    def integrity(self):
        results = []
        for file_id, meta in sorted(self.metadata.all().items()):
            result = self.storage.verify_and_repair(meta["owner"], file_id, meta["checksum"])
            result["file_id"] = file_id
            results.append(result)
            if result["repaired"]:
                log_operation("system", None, "RECOVER_REPLICA", file_id, "SUCCESS",
                              f"restored={','.join(result['repaired'])}")
        log_operation("system", None, "INTEGRITY_CHECK", None, "SUCCESS",
                      f"files={len(results)}")
        return results

    def status(self):
        distribution = {}
        for file_id, meta in sorted(self.metadata.all().items()):
            presence = self.storage.presence(meta.get("owner", ""), file_id)
            distribution[file_id] = [name for name, ok in presence.items() if ok]
        return {
            "active_sessions": self.sessions.active(),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.availability(),
            "distribution": distribution,
        }

    def config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_layout()

    def cleanup(self):
        """Delete user data; configuration in config/ is preserved."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not directory.exists():
                continue
            for child in directory.iterdir():
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    try:
                        child.unlink()
                    except OSError:
                        pass
        ensure_layout()
