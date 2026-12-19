"""Proxy server: authentication, sessions, permissions, locking and storage coordination."""
import os
import shutil

from distributed_fs import config, opqueue
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_event
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageManager

# Readers wait for an in-progress write to finish instead of failing immediately.
READ_WAIT_SECONDS = 5.0
MAX_NAME_LENGTH = 200
INVALID_NAME_CHARS = '/\\:*?"<>|'

# Accepted user supplied names mapped to the stored access level.
PERMISSION_ALIASES = {
    "writable": "writable",
    "write": "writable",
    "read-write": "writable",
    "read_write": "writable",
    "readwrite": "writable",
    "readonly": "readonly",
    "read-only": "readonly",
    "read_only": "readonly",
    "read": "readonly",
    "readonly-mode": "readonly",
    "private": "private",
    "owner": "private",
    "shared": "full",
    "public": "full",
    "full": "full",
    "all": "full",
}


def normalize_permission(value):
    """Map a user supplied permission string to a stored permission level."""
    key = (value or config.DEFAULT_PERMISSION).strip().lower()
    if key in PERMISSION_ALIASES:
        return PERMISSION_ALIASES[key]
    raise FSError("Invalid permission. Use writable, readonly, or private.")


def validate_file_name(name):
    """Reject names that could escape the storage directories or are malformed."""
    if (not name or len(name) > MAX_NAME_LENGTH or name in (".", "..")
            or name.startswith(".") or name.endswith(".tmp")
            or any(ch in name for ch in INVALID_NAME_CHARS) or "\x00" in name):
        raise FSError("Invalid file name.")


def access_allowed(user, owner, permission, operation):
    """Decide whether a user may perform an operation on a file.

    The owner always has full access. Other users are governed by the
    permission level: full allows everything, writable allows read and write,
    readonly allows read only and private allows nothing.
    """
    if user == owner:
        return True
    if operation == "delete":
        return permission == "full"
    if permission == "full":
        return True
    if permission == "writable":
        return operation in ("read", "write")
    if permission == "readonly":
        return operation == "read"
    return False


class Proxy:
    """Single entry point used by clients for every system operation."""

    def __init__(self):
        ensure_base_dirs()
        config.ensure_config_files()
        self.system_config = config.load_system_config()
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.storage.ensure_roots()
        self.sessions = SessionManager(self.system_config["max_clients"])

    # ----- helpers -----------------------------------------------------------

    def _timeout(self):
        return float(self.system_config.get("operation_timeout", 60))

    def _max_size(self):
        return int(self.system_config.get("max_file_size", 500 * 1024))

    def _session(self, session_id):
        info = self.sessions.get(session_id) if session_id else None
        if info is None:
            raise FSError("Not logged in.")
        return info

    def _resolve(self, user, name):
        """Resolve a file name to (file_id, owner).

        Lookup order: the current user's file, a full file identifier, then
        another user's file with the same name.
        """
        validate_file_name(name)
        own_id = f"{user}_{name}"
        owner = self.storage.locate(own_id)
        if owner is not None:
            return own_id, owner
        owner = self.storage.locate(name)
        if owner is not None:
            return name, owner
        for owner in self.storage.owners():
            if owner == user:
                continue
            file_id = f"{owner}_{name}"
            if self.storage.locate(file_id) == owner:
                return file_id, owner
        raise FSError("File not found.")

    def _authorize(self, session_id, name, operation):
        info = self._session(session_id)
        user = info["username"]
        file_id, owner = self._resolve(user, name)
        permission = config.get_permission(file_id)
        allowed = access_allowed(user, owner, permission, operation)
        log_event(user, "PERMISSION_CHECK", file_id,
                  "GRANTED" if allowed else "DENIED",
                  operation=operation, permission=permission)
        if not allowed:
            raise FSError("Permission denied.")
        return info, file_id, owner

    def _exclusive_op(self, info, file_id, operation, action):
        """Run a write-like action while holding the exclusive file lock and queue entry."""
        with FileLock(file_id, exclusive=True, timeout=0.0, stale_after=self._timeout(),
                      owner={"client_id": info["client_id"], "user": info["username"],
                             "operation": operation}):
            entry_id = opqueue.enqueue(file_id, info["client_id"], info["username"], operation)
            try:
                result = action()
            except Exception:
                opqueue.set_status(file_id, entry_id, "failed")
                raise
            opqueue.set_status(file_id, entry_id, "done")
            return result

    # ----- authentication and sessions ---------------------------------------

    def login(self, username, password):
        """Authenticate a user and return a new session ID."""
        users = config.load_users()
        if username not in users or users[username] != password:
            log_event(username, "LOGIN_FAILED", None, "FAILURE", reason="invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id, client_id = self.sessions.create(username, os.getpid())
        except FSError as error:
            log_event(username, "LOGIN_FAILED", None, "FAILURE", reason=str(error))
            raise
        log_event(username, "LOGIN_SUCCESS", None, "SUCCESS", client_id=client_id)
        return session_id

    def logout(self, session_id):
        info = self._session(session_id)
        self.sessions.remove(session_id)
        log_event(info["username"], "LOGOUT", None, "SUCCESS", client_id=info["client_id"])

    # ----- file operations ---------------------------------------------------

    def authorize(self, session_id, file_name, operation="read"):
        """Check permission for an operation and return the resolved file identifier."""
        _, file_id, _ = self._authorize(session_id, file_name, operation)
        return file_id

    def create_file(self, session_id, file_name, permission=None):
        info = self._session(session_id)
        user = info["username"]
        validate_file_name(file_name)
        level = normalize_permission(permission)
        file_id = f"{user}_{file_name}"
        self.storage.recover()
        if self.storage.locate(file_id) is not None:
            raise FSError("File already exists.")

        def action():
            self.storage.write_all(file_id, user, b"")
            config.set_permission(file_id, level)

        self._exclusive_op(info, file_id, "CREATE_FILE", action)
        log_event(user, "CREATE_FILE", file_id, "SUCCESS", permission=level)
        return file_id

    def read_file(self, session_id, file_name):
        info, file_id, owner = self._authorize(session_id, file_name, "read")
        self.storage.recover()
        with FileLock(file_id, exclusive=False, timeout=READ_WAIT_SECONDS,
                      stale_after=self._timeout()):
            content = self.storage.read(file_id, owner)
        log_event(info["username"], "READ_FILE", file_id, "SUCCESS",
                  size=len(content.encode("utf-8")))
        return content

    def write_file(self, session_id, file_name, content):
        if not isinstance(content, str):
            content = str(content)
        data = content.encode("utf-8")
        if len(data) > self._max_size():
            raise FSError("File exceeds the 500KB size limit.")
        info, file_id, owner = self._authorize(session_id, file_name, "write")
        self.storage.recover()
        self._exclusive_op(info, file_id, "WRITE_FILE",
                           lambda: self.storage.write_all(file_id, owner, data))
        log_event(info["username"], "WRITE_FILE", file_id, "SUCCESS", size=len(data))
        return file_id

    def delete_file(self, session_id, file_name):
        info, file_id, owner = self._authorize(session_id, file_name, "delete")
        self.storage.recover()

        def action():
            self.storage.delete_all(file_id, owner)
            config.remove_permission(file_id)

        self._exclusive_op(info, file_id, "DELETE_FILE", action)
        log_event(info["username"], "DELETE_FILE", file_id, "SUCCESS")
        return file_id

    def search(self, session_id, keyword):
        info = self._session(session_id)
        user = info["username"]
        needle = (keyword or "").lower()
        results = []
        for owner, file_id in self.storage.all_files():
            if needle in file_id.lower():
                permission = config.get_permission(file_id)
                results.append({
                    "file_id": file_id,
                    "owner": owner,
                    "permission": permission,
                    "accessible": access_allowed(user, owner, permission, "read"),
                    "locations": self.storage.locations(file_id, owner),
                })
        log_event(user, "SEARCH", keyword, "SUCCESS", matches=len(results))
        return results

    def list_files(self, session_id, owner=None):
        info = self._session(session_id)
        user = info["username"]
        target = owner or user
        if target not in config.load_users():
            raise FSError("User not found.")
        results = []
        for file_owner, file_id in self.storage.all_files():
            if file_owner != target:
                continue
            permission = config.get_permission(file_id)
            if target != user and permission == "private":
                continue
            results.append({
                "file_id": file_id,
                "name": file_id[len(target) + 1:],
                "owner": target,
                "permission": permission,
                "size": self.storage.file_size(file_id, target),
                "replicas": self.storage.replica_states(file_id, target),
            })
        log_event(user, "LIST_FILES", target, "SUCCESS", files=len(results))
        return results

    # ----- system operations -------------------------------------------------

    def integrity_check(self):
        """Verify existence and content consistency of every replica."""
        self.storage.recover()
        report = []
        total = len(self.storage.servers)
        for owner, file_id in self.storage.all_files():
            states = self.storage.replica_states(file_id, owner)
            hashes = self.storage.replica_hashes(file_id, owner)
            if not hashes:
                status = "LOST"
            elif len(hashes) < total:
                status = "DEGRADED"
            elif len(set(hashes.values())) > 1:
                status = "INCONSISTENT"
            else:
                status = "CONSISTENT"
            report.append({"file_id": file_id, "owner": owner,
                           "status": status, "replicas": states})
        return report

    def system_status(self):
        servers = {}
        for server in self.storage.servers:
            online = self.storage.is_online(server)
            servers[server] = {
                "status": "ONLINE" if online else "OFFLINE",
                "files": len(self.storage.files_on(server)),
            }
        distribution = {}
        for owner, file_id in self.storage.all_files():
            distribution[file_id] = self.storage.locations(file_id, owner)
        return {
            "active_sessions": self.sessions.count(),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "distribution": distribution,
        }

    def config_info(self):
        return {
            "storage_servers": len(self.storage.servers),
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": int(self._timeout()),
        }

    def init_system(self):
        ensure_base_dirs()
        config.ensure_config_files()
        self.storage.ensure_roots()
        log_event(None, "SYSTEM_INIT", "-", "SUCCESS")

    def cleanup_system(self):
        """Delete user data while keeping configuration files."""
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
        self.storage.ensure_roots()
        log_event(None, "SYSTEM_CLEANUP", "-", "SUCCESS")
