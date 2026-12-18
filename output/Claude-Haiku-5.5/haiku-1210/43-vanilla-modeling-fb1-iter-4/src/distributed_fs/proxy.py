"""Proxy server: sessions, authentication, permissions, storage and logging."""
import contextlib
import os
import shutil

from distributed_fs import opqueue, oplog, permissions, settings
from distributed_fs.errors import FsError
from distributed_fs.locking import FileLock
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import (
    StorageCluster,
    bump_version,
    make_file_id,
    validate_file_name,
)


def _clear_directory(directory):
    """Delete the contents of a directory but keep the directory itself."""
    if not os.path.isdir(directory):
        return
    for entry in os.listdir(directory):
        path = os.path.join(directory, entry)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass


class Proxy:
    """Proxy server that mediates all client requests."""

    def __init__(self):
        ensure_base_dirs()
        settings.ensure_config()
        raw = settings.load_system_config()
        self.system_config = {
            "cache_size": int(raw["cache_size"]),
            "max_clients": int(raw["max_clients"]),
            "operation_timeout": int(raw["operation_timeout"]),
            "storage_servers": list(raw["storage_servers"]),
            "replica_count": int(raw["replica_count"]),
            "max_file_size": int(raw["max_file_size"]),
        }
        self.max_clients = self.system_config["max_clients"]
        self.operation_timeout = self.system_config["operation_timeout"]
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.max_clients)

    # ----- helpers -------------------------------------------------------

    @staticmethod
    def _client_id():
        return "client_%d" % os.getpid()

    def _lock(self, resource, owner):
        return FileLock(resource, owner=owner, timeout=self.operation_timeout)

    @contextlib.contextmanager
    def _write_slot(self, file_id, user, operation):
        """Queue the operation, then hold the file write lock while running it."""
        client_id = self._client_id()
        opqueue.record(file_id, client_id, operation, "pending")
        lock = self._lock("file_" + file_id, user)
        if not lock.acquire(wait_seconds=1.0):
            opqueue.record(file_id, client_id, operation, "rejected")
            raise FsError("File is being written by another process. Please retry later.")
        status = "failed"
        try:
            yield
            status = "completed"
        finally:
            lock.release()
            opqueue.record(file_id, client_id, operation, status)

    def _username(self, session_id):
        session = self.sessions.get_session(session_id) if session_id else None
        if not session:
            raise FsError("Please login first.")
        return session["username"]

    def _optional_user(self, session_id):
        if not session_id:
            return "-"
        session = self.sessions.get_session(session_id)
        return session["username"] if session else "-"

    def _maintain(self):
        """Health check and automatic replica recovery."""
        repaired = self.storage.recover()
        if repaired:
            oplog.log_operation(
                "system", "RECOVER_REPLICA", "-", "-",
                "recovered %d replica(s)" % len(repaired),
            )
        return repaired

    def _resolve(self, user, file_name):
        validate_file_name(file_name)
        owner = self.storage.find_owner(user, file_name)
        if owner is None:
            raise FsError("File '%s' not found." % file_name)
        return owner

    def _verify(self, user, operation, owner, file_name):
        """Verify permission, log the verification and return the level."""
        file_id = make_file_id(owner, file_name)
        level = settings.get_permission(file_id) or permissions.DEFAULT_PERMISSION
        allowed = permissions.is_allowed(operation, user, owner, level)
        oplog.log_operation(
            user, "PERMISSION_CHECK", file_id, level,
            ("granted" if allowed else "denied") + " (%s)" % operation,
        )
        if not allowed:
            raise FsError("Permission denied.")
        return level

    # ----- session management --------------------------------------------

    def login(self, username, password):
        """Authenticate and open a session. Returns the session ID."""
        if not settings.authenticate(username, password):
            oplog.log_operation(username, "LOGIN_FAILED", "-", "-", "invalid credentials")
            raise FsError("Invalid username or password.")
        try:
            session_id = self.sessions.open_session(username, self._client_id(), os.getpid())
        except FsError as exc:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "-", str(exc))
            raise
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "-", "session " + session_id)
        return session_id

    def logout(self, session_id):
        session = self.sessions.get_session(session_id) if session_id else None
        username = session["username"] if session else "-"
        if session:
            self.sessions.close_session(session_id)
        oplog.log_operation(username, "LOGOUT", "-", "-", "success" if session else "no session")

    # ----- file operations -----------------------------------------------

    def create_file(self, session_id, file_name, permission):
        user = self._username(session_id)
        validate_file_name(file_name)
        if not permissions.is_valid_level(permission):
            raise FsError("Invalid permission level. Use one of: full, writable, readonly, private.")
        self._maintain()
        if self.storage.locate(user, file_name):
            raise FsError("File already exists.")
        file_id = make_file_id(user, file_name)
        with self._write_slot(file_id, user, "CREATE_FILE"):
            self.storage.write_all(user, file_name, "")
            settings.set_permission(file_id, permission)
            bump_version(file_name)
        oplog.log_operation(user, "CREATE_FILE", file_id, permission, "success")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        user = self._username(session_id)
        self._maintain()
        owner = self._resolve(user, file_name)
        level = self._verify(user, "read", owner, file_name)
        content = self.storage.read_text(owner, file_name)
        oplog.log_operation(user, "READ_FILE", make_file_id(owner, file_name), level, "success")
        return content

    def write_file(self, session_id, file_name, content):
        user = self._username(session_id)
        if len(content.encode("utf-8")) > self.system_config["max_file_size"]:
            raise FsError("File exceeds the 500KB size limit.")
        self._maintain()
        owner = self._resolve(user, file_name)
        level = self._verify(user, "write", owner, file_name)
        file_id = make_file_id(owner, file_name)
        with self._write_slot(file_id, user, "WRITE_FILE"):
            self.storage.write_all(owner, file_name, content)
            bump_version(file_name)
        oplog.log_operation(user, "WRITE_FILE", file_id, level, "success")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        user = self._username(session_id)
        self._maintain()
        owner = self._resolve(user, file_name)
        level = self._verify(user, "delete", owner, file_name)
        file_id = make_file_id(owner, file_name)
        with self._write_slot(file_id, user, "DELETE_FILE"):
            self.storage.delete_all(owner, file_name)
            settings.remove_permission(file_id)
            bump_version(file_name)
        oplog.log_operation(user, "DELETE_FILE", file_id, level, "success")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        user = self._username(session_id)
        needle = str(keyword).lower()
        permission_table = settings.load_permissions()
        matches = []
        for (owner, file_name), servers in sorted(self.storage.file_index().items()):
            if needle not in file_name.lower():
                continue
            level = permission_table.get(make_file_id(owner, file_name)) or permissions.DEFAULT_PERMISSION
            if not permissions.is_allowed("read", user, owner, level):
                continue
            matches.append({
                "name": file_name,
                "owner": owner,
                "permission": level,
                "replicas": servers,
            })
        oplog.log_operation(user, "SEARCH", keyword, "-", "%d match(es)" % len(matches))
        return matches

    def list_files(self, session_id, owner=None):
        user = self._username(session_id)
        target = owner or user
        permission_table = settings.load_permissions()
        rows = []
        for (file_owner, file_name), servers in sorted(self.storage.file_index().items()):
            if file_owner != target:
                continue
            level = permission_table.get(make_file_id(file_owner, file_name)) or permissions.DEFAULT_PERMISSION
            if not permissions.is_allowed("read", user, file_owner, level):
                continue
            rows.append({
                "name": file_name,
                "owner": file_owner,
                "permission": level,
                "size": self.storage.file_size(file_owner, file_name),
                "replicas": servers,
            })
        oplog.log_operation(user, "LIST_FILES", target, "-", "%d file(s)" % len(rows))
        return rows

    # ----- system management ---------------------------------------------

    def integrity_check(self, session_id=None):
        user = self._optional_user(session_id)
        report = self.storage.integrity_report()
        repaired = self._maintain()
        issues = sum(1 for item in report if item["status"] != "CONSISTENT")
        oplog.log_operation(user, "INTEGRITY_CHECK", "-", "-", "%d file(s), %d issue(s)" % (len(report), issues))
        return {"files": report, "repaired": repaired}

    def status(self):
        health = self.storage.check_health()
        repaired = self._maintain()
        index = self.storage.file_index()
        distribution = {server: [] for server in self.storage.server_names}
        for (owner, file_name), servers in sorted(index.items()):
            for server in servers:
                distribution[server].append(make_file_id(owner, file_name))
        active = self.sessions.active_sessions()
        clients = []
        for session_id, session in sorted(active.items(), key=lambda item: str(item[1].get("client_id", ""))):
            clients.append({
                "session_id": session_id,
                "client_id": session.get("client_id", "-"),
                "username": session.get("username", "-"),
                "pid": session.get("pid"),
            })
        return {
            "active_sessions": len(clients),
            "max_clients": self.max_clients,
            "clients": clients,
            "servers": {s: ("healthy" if health[s] else "unhealthy") for s in self.storage.server_names},
            "recovered_replicas": len(repaired),
            "distribution": distribution,
            "file_count": len(index),
        }

    def config(self):
        return {
            "storage_servers": list(self.system_config["storage_servers"]),
            "storage_server_count": len(self.system_config["storage_servers"]),
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
            "replica_count": self.system_config["replica_count"],
            "max_file_size": self.system_config["max_file_size"],
        }

    def init_system(self):
        ensure_base_dirs()
        settings.ensure_config()
        return "System initialized."

    def cleanup_system(self, session_id=None):
        user = self._optional_user(session_id)
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_base_dirs()
        oplog.log_operation(user, "CLEANUP", "-", "-", "user data removed")
        return "System cleaned up."
