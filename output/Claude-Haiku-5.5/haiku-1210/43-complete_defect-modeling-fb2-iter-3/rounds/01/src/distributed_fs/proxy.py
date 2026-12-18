"""Proxy server: authentication, permission checks, replication and audit logging."""
import os
import shutil
from contextlib import contextmanager

from distributed_fs import settings
from distributed_fs.errors import FileSystemError
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import queued
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageCluster, digest_of, validate_file_name

BUSY_MESSAGE = "File is being written by another process, please retry later."


def _version_of(file_id, data):
    return f"{file_id}:{digest_of(data)}"


class Proxy:
    def __init__(self):
        settings.ensure_layout()
        self.system_config = settings.load_system_config()
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.max_clients = int(self.system_config["max_clients"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionStore(self.max_clients, self.operation_timeout)

    # ------------------------------------------------------------------ helpers
    @contextmanager
    def _lock(self, resource, busy_message=BUSY_MESSAGE, wait=1.0):
        lock = FileLock(resource, self.operation_timeout)
        if not lock.acquire(wait=wait):
            raise FileSystemError(busy_message)
        try:
            yield lock
        finally:
            lock.release()

    def _session(self, session_id):
        record = self.sessions.get(session_id)
        if record is None:
            raise FileSystemError("Please login first.")
        return record

    def _audited(self, user, operation, target, func, **details):
        try:
            result = func()
        except FileSystemError as exc:
            log_operation(user, operation, target, f"failed: {exc}", **details)
            raise
        log_operation(user, operation, target, "success", **details)
        return result

    def _load_permissions(self):
        data = settings.read_json(settings.PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _permission_level(self, file_id):
        return self._load_permissions().get(file_id, settings.DEFAULT_PERMISSION)

    def _set_permission(self, file_id, level):
        with self._lock("permissions", "Permission store is busy, please retry later.", wait=3.0):
            perms = self._load_permissions()
            if level is None:
                perms.pop(file_id, None)
            else:
                perms[file_id] = level
            settings.write_json_atomic(settings.PERMISSIONS_FILE, perms)

    @staticmethod
    def _is_allowed(is_owner, level, operation):
        if is_owner or level == "full":
            return True
        if level == "writable":
            return operation in ("read", "write")
        if level == "readonly":
            return operation == "read"
        return False  # private: owner only

    def _check_access(self, user, owner, file_id, operation):
        level = self._permission_level(file_id)
        allowed = self._is_allowed(user == owner, level, operation)
        log_operation(
            user, "PERMISSION_CHECK", file_id,
            "ALLOWED" if allowed else "DENIED",
            requested=operation, permission=level,
        )
        if not allowed:
            raise FileSystemError("Permission denied.")

    def _resolve(self, user, name):
        """Return (owner, file_id) for the user's own file, else another user's file of that name."""
        validate_file_name(name)
        own_id = f"{user}_{name}"
        if self.storage.file_exists(user, own_id):
            return user, own_id
        for file_id, owner in sorted(self.storage.owned_files().items()):
            if owner != user and file_id == f"{owner}_{name}":
                return owner, file_id
        return None

    def _require_resolved(self, user, name):
        resolved = self._resolve(user, name)
        if resolved is None:
            raise FileSystemError("File not found.")
        return resolved

    def _repair_locked(self, owner, file_id, wait=0.0):
        lock = FileLock(f"file_{file_id}", self.operation_timeout)
        if not lock.acquire(wait=wait):
            return []
        try:
            recovered = self.storage.repair(owner, file_id)
        finally:
            lock.release()
        if recovered:
            log_operation("system", "RECOVER_REPLICA", file_id, "success", servers=",".join(recovered))
        return recovered

    # --------------------------------------------------------------- sessions
    def login(self, username, password):
        users = settings.load_users()
        if username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "failed: user does not exist")
            raise FileSystemError("User does not exist.")
        entry = users[username]
        expected = entry.get("password") if isinstance(entry, dict) else None
        if expected is None or str(expected) != str(password):
            log_operation(username, "LOGIN_FAILED", "-", "failed: incorrect password")
            raise FileSystemError("Incorrect password.")
        try:
            record = self.sessions.create(username)
        except FileSystemError as exc:
            log_operation(username, "LOGIN_FAILED", "-", f"failed: {exc}")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "success",
                      session=record["session_id"][:8], client=record["client_id"])
        return record["session_id"]

    def logout(self, session_id):
        record = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(record["username"], "LOGOUT", "-", "success")

    # ------------------------------------------------------------ file operations
    def create_file(self, session_id, file_name, permission):
        record = self._session(session_id)
        level = str(permission).lower()
        return self._audited(
            record["username"], "CREATE_FILE", file_name,
            lambda: self._do_create(record, file_name, level),
            permission=level,
        )

    def _do_create(self, record, name, level):
        user = record["username"]
        validate_file_name(name)
        if level not in settings.PERMISSION_LEVELS:
            raise FileSystemError("Invalid permission level. Use full, writable, readonly or private.")
        file_id = f"{user}_{name}"
        with queued(record["client_id"], "CREATE_FILE", file_id):
            with self._lock(f"file_{file_id}"):
                if self.storage.file_exists(user, file_id):
                    raise FileSystemError("File already exists.")
                self.storage.write_replicas(user, file_id, b"")
                self._set_permission(file_id, level)
        return file_id

    def read_file(self, session_id, file_name):
        record = self._session(session_id)
        return self._audited(
            record["username"], "READ_FILE", file_name,
            lambda: self._do_read(record, file_name),
        )

    def _do_read(self, record, name):
        user = record["username"]
        owner, file_id = self._require_resolved(user, name)
        self._check_access(user, owner, file_id, "read")
        with queued(record["client_id"], "READ_FILE", file_id):
            data = self.storage.read_bytes(owner, file_id)
            if data is None:
                raise FileSystemError("No healthy replica is available.")
            self._repair_locked(owner, file_id)
        return data.decode("utf-8", errors="replace")

    def get_version(self, session_id, file_name):
        """Return the current version of a file without permission logging (used for cache validation)."""
        record = self._session(session_id)
        owner, file_id = self._require_resolved(record["username"], file_name)
        data = self.storage.read_bytes(owner, file_id)
        if data is None:
            raise FileSystemError("No healthy replica is available.")
        return {"file_id": file_id, "owner": owner, "version": _version_of(file_id, data)}

    def authorize(self, session_id, operation, file_name):
        """Verify permission for an operation (logged) and return the current version."""
        record = self._session(session_id)
        user = record["username"]
        owner, file_id = self._require_resolved(user, file_name)
        self._check_access(user, owner, file_id, operation)
        data = self.storage.read_bytes(owner, file_id)
        if data is None:
            raise FileSystemError("No healthy replica is available.")
        return {"file_id": file_id, "owner": owner, "version": _version_of(file_id, data)}

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        return self._audited(
            record["username"], "WRITE_FILE", file_name,
            lambda: self._do_write(record, file_name, content),
        )

    def _do_write(self, record, name, content):
        user = record["username"]
        if not isinstance(content, str):
            raise FileSystemError("Content must be text.")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FileSystemError("File exceeds the 500KB size limit.")
        owner, file_id = self._require_resolved(user, name)
        self._check_access(user, owner, file_id, "write")
        with queued(record["client_id"], "WRITE_FILE", file_id):
            with self._lock(f"file_{file_id}"):
                self.storage.write_replicas(owner, file_id, data)
        return {"file_id": file_id, "owner": owner, "version": _version_of(file_id, data)}

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        return self._audited(
            record["username"], "DELETE_FILE", file_name,
            lambda: self._do_delete(record, file_name),
        )

    def _do_delete(self, record, name):
        user = record["username"]
        owner, file_id = self._require_resolved(user, name)
        self._check_access(user, owner, file_id, "delete")
        with queued(record["client_id"], "DELETE_FILE", file_id):
            with self._lock(f"file_{file_id}"):
                self.storage.remove_replicas(owner, file_id)
                self._set_permission(file_id, None)
        return file_id

    def search(self, session_id, keyword):
        record = self._session(session_id)
        user = record["username"]
        results = []
        for file_id, owner in sorted(self.storage.owned_files().items()):
            name = file_id[len(owner) + 1:]
            if keyword.lower() in name.lower():
                results.append({
                    "file_id": file_id,
                    "owner": owner,
                    "name": name,
                    "locations": self.storage.locations(owner, file_id),
                    "permission": self._permission_level(file_id),
                })
        log_operation(user, "SEARCH_FILE", keyword, "success", matches=len(results))
        return results

    def list_files(self, session_id, username):
        record = self._session(session_id)
        return self._audited(
            record["username"], "LIST_FILES", username,
            lambda: self._do_list(username),
        )

    def _do_list(self, username):
        if username not in settings.load_users():
            raise FileSystemError("User does not exist.")
        entries = []
        for file_id, owner in sorted(self.storage.owned_files().items()):
            if owner != username:
                continue
            states = self.storage.analyze(owner, file_id)
            entries.append({
                "name": file_id[len(owner) + 1:],
                "file_id": file_id,
                "owner": owner,
                "size": self.storage.file_size(owner, file_id),
                "permission": self._permission_level(file_id),
                "replicas": {server: info["state"] for server, info in states.items()},
            })
        return entries

    # ------------------------------------------------------- integrity / status
    @staticmethod
    def _consistency(states):
        digests = {info["digest"] for info in states.values() if info["state"] == "OK"}
        if not digests:
            return "LOST"
        if len(digests) > 1 or any(info["state"] == "MISSING" for info in states.values()):
            return "INCONSISTENT"
        if any(info["state"] == "UNAVAILABLE" for info in states.values()):
            return "DEGRADED"
        return "CONSISTENT"

    @staticmethod
    def _needs_repair(states):
        digests = {info["digest"] for info in states.values() if info["state"] == "OK"}
        return len(digests) > 1 or any(info["state"] == "MISSING" for info in states.values())

    def integrity_check(self):
        results = []
        for file_id, owner in sorted(self.storage.owned_files().items()):
            before = self.storage.analyze(owner, file_id)
            recovered = []
            if self._needs_repair(before):
                recovered = self._repair_locked(owner, file_id, wait=1.0)
            after = self.storage.analyze(owner, file_id) if recovered else before
            results.append({
                "file_id": file_id,
                "owner": owner,
                "replicas": {server: info["state"] for server, info in after.items()},
                "status": self._consistency(after),
                "recovered": recovered,
            })
        log_operation("-", "INTEGRITY_CHECK", "all", "success", files=len(results))
        return results

    def status(self):
        active = [
            {
                "session_id": record.get("session_id", "")[:8],
                "username": record.get("username"),
                "client_id": record.get("client_id"),
                "login_time": record.get("login_time"),
            }
            for record in self.sessions.active()
        ]
        servers = {
            server: ("HEALTHY" if self.storage.is_healthy(server) else "UNAVAILABLE")
            for server in self.storage.server_names
        }
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "storage_servers": servers,
            "distribution": self.storage.server_file_counts(),
            "file_count": len(self.storage.owned_files()),
        }

    # ------------------------------------------------------------ system
    def init_system(self):
        settings.ensure_layout()

    def cleanup_system(self):
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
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
        settings.ensure_layout()
