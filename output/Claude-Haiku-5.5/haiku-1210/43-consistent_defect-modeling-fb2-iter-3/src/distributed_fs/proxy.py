"""Proxy server: authentication, permission checks, file operations and coordination."""
import functools
import os
import re
import time
from contextlib import contextmanager

from distributed_fs import paths
from distributed_fs.config import (
    ensure_default_configs,
    load_permission_policy,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.fileutil import clear_directory
from distributed_fs.locks import LockManager
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.op_queue import complete, enqueue
from distributed_fs.permissions import is_allowed, normalize_level
from distributed_fs.protocol import (
    STATUS_CONFLICT,
    STATUS_BUSY,
    STATUS_DENIED,
    STATUS_ERROR,
    STATUS_NOT_FOUND,
    STATUS_OK,
    STATUS_UNAUTHORIZED,
    STATUS_UNAVAILABLE,
    Request,
    Response,
)
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import FileIndex, StorageCluster

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
BUSY_MESSAGE = "File is being written by another process. Please retry later."
INDEX_BUSY_MESSAGE = "File index is busy. Please retry later."
INDEX_LOCK = "index"
INDEX_WAIT = 5.0
LOGIN_REQUIRED = "Please login first."
OPERATIONS = ("read", "write", "delete")


def _safe(method):
    """Convert FSError raised inside a public method into a Response."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except FSError as error:
            return Response(error.status_code, error.message)
    return wrapper


class Proxy:
    def __init__(self):
        paths.ensure_layout()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.users = load_users()
        self.policy = load_permission_policy()
        self.max_file_size = int(self.system_config["max_file_size"])
        self.locks = LockManager(timeout=self.system_config["operation_timeout"])
        self.sessions = SessionStore(self.locks, self.system_config["max_clients"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        for sid in self.storage.server_ids:
            os.makedirs(self.storage.server_root(sid), exist_ok=True)
        self.index = FileIndex()

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _write_lock(key):
        return f"write_{key}"

    @contextmanager
    def _locked(self, name, wait=0.0, message=BUSY_MESSAGE):
        with self.locks.hold(name, wait=wait) as acquired:
            if not acquired:
                raise FSError(message, STATUS_BUSY)
            yield

    def _require_session(self, session_id):
        if not session_id:
            raise FSError(LOGIN_REQUIRED, STATUS_UNAUTHORIZED)
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Session is not valid. Please login first.", STATUS_UNAUTHORIZED)
        return session["username"], session.get("client_id", "unknown")

    def _find_entry(self, username, file_name):
        """Resolve a file name: current user's file first, otherwise another user's."""
        index = self.index.load()
        own_key = FileIndex.key(username, file_name)
        if own_key in index:
            return own_key, index[own_key]
        for key in sorted(index):
            entry = index[key]
            if entry.get("file_name") == file_name:
                return key, entry
        raise FSError("File not found.", STATUS_NOT_FOUND)

    def _authorize(self, username, operation, key, entry):
        level = entry.get("permission", "private")
        is_owner = entry.get("owner") == username
        granted = is_allowed(self.policy, operation, is_owner, level)
        log_permission_check(username, operation, key, level, granted)
        if not granted:
            raise FSError("Permission denied.", STATUS_DENIED)

    @staticmethod
    def _check_name(file_name):
        if not file_name or not NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name.", STATUS_ERROR)

    @staticmethod
    def _pid_alive(pid):
        if not isinstance(pid, int) or pid <= 0:
            return False
        if os.name != "posix":
            return True
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False
        return True

    # ------------------------------------------------------------ session ops

    @_safe
    def login(self, username, password):
        if username not in self.users:
            log_operation(username, "LOGIN_FAILED", None, "USER_NOT_FOUND")
            return Response(STATUS_UNAUTHORIZED, "User does not exist.")
        if self.users[username] != password:
            log_operation(username, "LOGIN_FAILED", None, "INCORRECT_PASSWORD")
            return Response(STATUS_UNAUTHORIZED, "Incorrect password.")
        session_id = self.sessions.create(username)
        if session_id is None:
            log_operation(username, "LOGIN_FAILED", None, "MAX_CLIENTS_REACHED")
            return Response(STATUS_UNAVAILABLE, "Maximum number of clients reached.")
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS", f"session={session_id}")
        return Response(STATUS_OK, "Login successful.", session_id)

    @_safe
    def logout(self, session_id):
        username, _ = self._require_session(session_id)
        self.sessions.remove(session_id)
        log_operation(username, "LOGOUT", None, "SUCCESS")
        return Response(STATUS_OK, "Logged out successfully.")

    @_safe
    def check_access(self, session_id, file_name, operation):
        username, _ = self._require_session(session_id)
        if operation not in OPERATIONS:
            raise FSError("Unknown operation.", STATUS_ERROR)
        key, entry = self._find_entry(username, file_name)
        self._authorize(username, operation, key, entry)
        return Response(STATUS_OK, "Access granted.")

    # ------------------------------------------------------------- file ops

    @_safe
    def create_file(self, session_id, file_name, permission="writable"):
        username, client_id = self._require_session(session_id)
        self._check_name(file_name)
        level = normalize_level(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, private or shared.", STATUS_ERROR)
        key = FileIndex.key(username, file_name)
        request = Request("CREATE_FILE", username, {"file": key, "permission": level})
        with self._locked(self._write_lock(key)):
            enqueue(key, client_id, request)
            status = "failed"
            try:
                with self._locked(INDEX_LOCK, wait=INDEX_WAIT, message=INDEX_BUSY_MESSAGE):
                    index = self.index.load()
                    if key in index:
                        raise FSError("File already exists.", STATUS_CONFLICT)
                    replicas = self.storage.write_replicas(username, file_name, b"")
                    now = time.time()
                    index[key] = {
                        "owner": username,
                        "file_name": file_name,
                        "permission": level,
                        "size": 0,
                        "replicas": replicas,
                        "created_at": now,
                        "modified_at": now,
                    }
                    self.index.save(index)
                status = "completed"
            except FSError as error:
                log_operation(username, "CREATE_FILE", key, "FAILED", error.message)
                raise
            finally:
                complete(key, request.request_id, status)
        log_operation(username, "CREATE_FILE", key, "SUCCESS", f"permission={level}")
        return Response(STATUS_OK, "File created successfully.")

    @_safe
    def write_file(self, session_id, file_name, content):
        username, client_id = self._require_session(session_id)
        key, entry = self._find_entry(username, file_name)
        self._authorize(username, "write", key, entry)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.", STATUS_ERROR)
        request = Request("WRITE_FILE", username, {"file": key, "size": len(data)})
        with self._locked(self._write_lock(key)):
            enqueue(key, client_id, request)
            status = "failed"
            try:
                replicas = self.storage.write_replicas(entry["owner"], entry["file_name"], data)
                with self._locked(INDEX_LOCK, wait=INDEX_WAIT, message=INDEX_BUSY_MESSAGE):
                    index = self.index.load()
                    if key in index:
                        index[key].update({
                            "size": len(data),
                            "replicas": replicas,
                            "modified_at": time.time(),
                        })
                        self.index.save(index)
                status = "completed"
            except FSError as error:
                log_operation(username, "WRITE_FILE", key, "FAILED", error.message)
                raise
            finally:
                complete(key, request.request_id, status)
        log_operation(username, "WRITE_FILE", key, "SUCCESS", f"size={len(data)}")
        return Response(STATUS_OK, "File written successfully.")

    def read_file(self, session_id, file_name):
        """Return the file content as a string. Raises FSError on failure."""
        username, _ = self._require_session(session_id)
        key, entry = self._find_entry(username, file_name)
        self._authorize(username, "read", key, entry)
        try:
            self.storage.recover(entry["owner"], entry["file_name"], entry.get("size"))
        except FSError:
            pass
        data = self.storage.read_content(entry["owner"], entry["file_name"])
        log_operation(username, "READ_FILE", key, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    @_safe
    def delete_file(self, session_id, file_name):
        username, client_id = self._require_session(session_id)
        key, entry = self._find_entry(username, file_name)
        self._authorize(username, "delete", key, entry)
        request = Request("DELETE_FILE", username, {"file": key})
        with self._locked(self._write_lock(key)):
            enqueue(key, client_id, request)
            status = "failed"
            try:
                with self._locked(INDEX_LOCK, wait=INDEX_WAIT, message=INDEX_BUSY_MESSAGE):
                    index = self.index.load()
                    self.storage.delete_replicas(entry["owner"], entry["file_name"])
                    index.pop(key, None)
                    self.index.save(index)
                status = "completed"
            except FSError as error:
                log_operation(username, "DELETE_FILE", key, "FAILED", error.message)
                raise
            finally:
                complete(key, request.request_id, status)
        log_operation(username, "DELETE_FILE", key, "SUCCESS")
        return Response(STATUS_OK, "File deleted successfully.")

    @_safe
    def search_files(self, session_id, keyword):
        username, _ = self._require_session(session_id)
        needle = (keyword or "").lower()
        found = {}
        for sid in self.storage.server_ids:
            if not self.storage.is_healthy(sid):
                continue
            root = self.storage.server_root(sid)
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                prefix = owner + "_"
                for fname in sorted(os.listdir(owner_dir)):
                    if not fname.startswith(prefix):
                        continue
                    name = fname[len(prefix):]
                    if needle not in name.lower():
                        continue
                    found.setdefault(FileIndex.key(owner, name), set()).add(sid)
        index = self.index.load()
        lines = []
        for key in sorted(found):
            permission = index.get(key, {}).get("permission", "unknown")
            servers = ",".join(sorted(found[key]))
            lines.append(f"{key} | permission={permission} | servers={servers}")
        message = "\n".join(lines) if lines else "No matching files found."
        log_operation(username, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(lines)}")
        return Response(STATUS_OK, message)

    @_safe
    def list_files(self, session_id, target_user=None):
        username, _ = self._require_session(session_id)
        target = target_user or username
        index = self.index.load()
        lines = []
        for key in sorted(index):
            entry = index[key]
            if entry.get("owner") != target:
                continue
            if target != username and not is_allowed(self.policy, "read", False, entry.get("permission")):
                continue
            states = self.storage.replica_states(target, entry["file_name"])
            distribution = ", ".join(
                f"{sid}:{'OK' if st == 'ok' else st}" for sid, st in sorted(states.items()))
            lines.append(
                f"{entry['file_name']} | permission={entry.get('permission')} | "
                f"size={entry.get('size', 0)} bytes | replicas: {distribution}")
        if lines:
            message = f"Files of {target}:\n" + "\n".join(lines)
        else:
            message = f"No files found for user {target}."
        log_operation(username, "LIST_FILES", target, "SUCCESS")
        return Response(STATUS_OK, message)

    # ------------------------------------------------------- system ops

    @_safe
    def integrity_check(self, session_id=None):
        index = self.index.load()
        if not index:
            return Response(STATUS_OK, "No files to check.")
        lines = ["Integrity check results:"]
        for key in sorted(index):
            entry = index[key]
            owner, name = entry["owner"], entry["file_name"]
            size = entry.get("size")
            states = self.storage.check_replicas(owner, name, size)
            if any(st != "ok" for st in states.values()):
                try:
                    self.storage.recover(owner, name, size)
                    states = self.storage.check_replicas(owner, name, size)
                except FSError:
                    pass
            consistent = bool(states) and all(st == "ok" for st in states.values())
            status = "CONSISTENT" if consistent else "INCONSISTENT"
            detail = ", ".join(f"{sid}={st}" for sid, st in sorted(states.items()))
            lines.append(f"{key}: {status} [{detail}]")
        log_operation("system", "INTEGRITY_CHECK", None, "SUCCESS")
        return Response(STATUS_OK, "\n".join(lines))

    @_safe
    def system_status(self):
        max_clients = self.system_config["max_clients"]
        lines = [f"Active Sessions: {self.sessions.active_count()} / {max_clients}", "Storage servers:"]
        for sid in self.storage.server_ids:
            state = "healthy" if self.storage.is_healthy(sid) else "unavailable"
            lines.append(f"  {sid}: {state} ({self.storage.server_root(sid)})")
        index = self.index.load()
        counts = {sid: 0 for sid in self.storage.server_ids}
        for entry in index.values():
            for sid in entry.get("replicas", []):
                if sid in counts:
                    counts[sid] += 1
        lines.append("File distribution:")
        for sid in self.storage.server_ids:
            lines.append(f"  {sid}: {counts[sid]} replica(s)")
        lines.append(f"Total files: {len(index)}")
        return Response(STATUS_OK, "\n".join(lines))

    @_safe
    def get_config(self):
        lines = [
            f"Storage servers: {len(self.storage.server_ids)}",
            f"Maximum clients: {self.system_config['max_clients']}",
            f"Cache capacity limit: {self.system_config['cache_size']} files",
            f"Operation timeout: {self.system_config['operation_timeout']} seconds",
        ]
        return Response(STATUS_OK, "\n".join(lines))

    @_safe
    def initialize(self):
        paths.ensure_layout()
        ensure_default_configs()
        for sid in self.storage.server_ids:
            os.makedirs(self.storage.server_root(sid), exist_ok=True)
        log_operation("system", "INIT", None, "SUCCESS")
        return Response(STATUS_OK, "System initialized.")

    @_safe
    def cleanup(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            clear_directory(directory)
        paths.ensure_layout()
        for sid in self.storage.server_ids:
            os.makedirs(self.storage.server_root(sid), exist_ok=True)
        log_operation("system", "CLEANUP", None, "SUCCESS")
        return Response(STATUS_OK, "System cleaned up. User data deleted; configuration preserved.")
