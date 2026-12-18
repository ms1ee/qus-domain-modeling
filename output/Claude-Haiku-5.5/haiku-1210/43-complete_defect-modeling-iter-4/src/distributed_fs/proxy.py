"""Proxy server: authentication, sessions, metadata, permissions and routing."""
import os
import re
import shutil
import time
import uuid
from contextlib import contextmanager

from . import storage
from .config_store import (
    VALID_PERMISSIONS,
    ensure_config_files,
    load_system_config,
    load_users,
    read_json,
    write_json,
)
from .errors import FSError
from .locking import FileLock
from .logger import log_operation
from .paths import (
    CLIENTS_DIR,
    FILE_INDEX_FILE,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SERVERS_DIR,
    SESSIONS_FILE,
    ensure_base_dirs,
)
from .protocol import complete_operation, enqueue_operation

FILE_BUSY_MESSAGE = "File is being written by another process, please retry later."
SESSION_BUSY_MESSAGE = "Session store is busy, please retry later."
METADATA_BUSY_MESSAGE = "Metadata store is busy, please retry later."
_FILE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]{0,199}")


def _file_id(owner, file_name):
    return f"{owner}_{file_name}"


def _validate_file_name(file_name):
    if not isinstance(file_name, str) or not _FILE_NAME_RE.fullmatch(file_name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 200 characters).")


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError:
            pass


class Proxy:
    """Central coordinator used by all clients in this system."""

    def __init__(self):
        ensure_base_dirs()
        ensure_config_files()
        self.system_config = load_system_config()
        self.system_config["cache_size"] = int(self.system_config["cache_capacity_limit"])

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def _timeout(self):
        return float(self.system_config["operation_timeout_seconds"])

    def _update_json(self, lock_name, path, default, mutate, message=METADATA_BUSY_MESSAGE):
        """Load a JSON store under a lock, apply mutate, and save it back."""
        with FileLock(lock_name, timeout=self._timeout, wait=5.0, message=message):
            data = read_json(path, default)
            result = mutate(data)
            write_json(path, data)
        return result

    @staticmethod
    def _prune(sessions):
        """Keep only online sessions whose process is still alive."""
        live = {}
        for session_id, info in sessions.items():
            if not isinstance(info, dict) or info.get("login_status") != "online":
                continue
            if os.name != "nt" and not _pid_alive(info.get("pid")):
                continue
            live[session_id] = info
        return live

    def _validate_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        info = read_json(SESSIONS_FILE, {}).get(session_id)
        if not isinstance(info, dict) or info.get("login_status") != "online":
            raise FSError("Please login first.")
        return info

    @staticmethod
    def _permission_level(file_id):
        return read_json(PERMISSIONS_FILE, {}).get(file_id, "private")

    @staticmethod
    def _can_access(username, owner, level, action):
        if username == owner:
            return True
        if level == "private":
            return False
        if action == "read":
            return level in ("full", "writable", "readonly")
        if action == "write":
            return level in ("full", "writable")
        if action == "delete":
            return level == "full"
        return False

    def _check_permission(self, ctx, username, owner, file_id, level, action):
        allowed = self._can_access(username, owner, level, action)
        verdict = "GRANTED" if allowed else "DENIED"
        ctx["verification"] = verdict
        log_operation(username, f"PERMISSION_CHECK_{action.upper()}", file_id,
                      "SUCCESS" if allowed else "FAILED", level, verdict)
        if not allowed:
            raise FSError("Permission denied.")

    @staticmethod
    def _resolve(username, file_name, index):
        """Find the file id: current user's own file first, else another user's."""
        own = _file_id(username, file_name)
        if own in index and index[own].get("owner") == username \
                and index[own].get("file_name") == file_name:
            return own
        for file_id in sorted(index):
            if index[file_id].get("file_name") == file_name:
                return file_id
        return None

    @contextmanager
    def _queued(self, info, operation, target):
        """Create an operation queue file, run the operation, and log the result."""
        username = info["username"]
        ctx = {"target": target or "-", "level": "-", "verification": "-", "result": "FAILED"}
        queue_path = enqueue_operation(info.get("client_id", "client"), operation,
                                       target, username)
        try:
            yield ctx
            ctx["result"] = "SUCCESS"
        except Exception as exc:
            ctx["result"] = f"FAILED: {exc}"
            raise
        finally:
            complete_operation(queue_path, ctx["result"])
            log_operation(username, operation, ctx["target"], ctx["result"],
                          ctx["level"], ctx["verification"])

    def _read_content(self, owner, file_id, username):
        """Read a file's content, repairing replicas when no write is in progress."""
        lock = FileLock(f"file_{file_id}", timeout=self._timeout, wait=0.0)
        if not lock.acquire():
            return storage.majority_content(storage.replica_contents(owner, file_id))
        try:
            content, recovered = storage.sync_replicas(owner, file_id)
        finally:
            lock.release()
        if recovered:
            log_operation(username, "RECOVER_REPLICA", file_id,
                          f"RECOVERED {','.join(recovered)}")
        return content

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        """Authenticate a user and create a session. Returns the session id."""
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED: invalid credentials")
            raise FSError("Login failed: invalid username or password.")

        pid = os.getpid()
        session_id = f"{username}-{pid}-{uuid.uuid4().hex[:8]}"
        max_clients = int(self.system_config["max_client_count"])

        def mutate(sessions):
            live = self._prune(sessions)
            sessions.clear()
            sessions.update(live)
            if len(live) >= max_clients:
                raise FSError("Maximum number of clients reached.")
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": f"client_{pid}",
                "username": username,
                "login_status": "online",
                "pid": pid,
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }

        try:
            self._update_json("meta_sessions", SESSIONS_FILE, {}, mutate,
                              message=SESSION_BUSY_MESSAGE)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", f"FAILED: {exc.message}")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        """End a session."""
        info = self._validate_session(session_id)

        def mutate(sessions):
            sessions.pop(session_id, None)

        self._update_json("meta_sessions", SESSIONS_FILE, {}, mutate,
                          message=SESSION_BUSY_MESSAGE)
        log_operation(info["username"], "LOGOUT", "-", "SUCCESS")
        return "Logged out successfully."

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        info = self._validate_session(session_id)
        username = info["username"]
        _validate_file_name(file_name)
        if permission not in VALID_PERMISSIONS:
            raise FSError("Invalid permission level. Use one of: full, writable, readonly, private.")
        file_id = _file_id(username, file_name)
        with self._queued(info, "CREATE_FILE", file_id) as ctx:
            ctx["level"] = permission
            with FileLock(f"file_{file_id}", timeout=self._timeout, wait=0.0,
                          message=FILE_BUSY_MESSAGE):
                def add_entry(index):
                    if file_id in index:
                        raise FSError("File already exists.")
                    written = storage.write_replicas(username, file_id, "")
                    if not written:
                        raise FSError("No storage server is available.")
                    now = time.strftime("%Y-%m-%d %H:%M:%S")
                    index[file_id] = {
                        "file_id": file_id,
                        "file_name": file_name,
                        "owner": username,
                        "creation_time": now,
                        "modified_time": now,
                        "size": 0,
                        "replicas": written,
                    }

                self._update_json("meta_index", FILE_INDEX_FILE, {}, add_entry)

                def set_permission(perms):
                    perms[file_id] = permission

                self._update_json("meta_permissions", PERMISSIONS_FILE, {}, set_permission)
            return "File created successfully."

    def read_file(self, session_id, file_name):
        info = self._validate_session(session_id)
        username = info["username"]
        with self._queued(info, "READ_FILE", file_name) as ctx:
            index = read_json(FILE_INDEX_FILE, {})
            file_id = self._resolve(username, file_name, index)
            if file_id is None:
                raise FSError("File not found.")
            ctx["target"] = file_id
            meta = index[file_id]
            level = self._permission_level(file_id)
            ctx["level"] = level
            self._check_permission(ctx, username, meta["owner"], file_id, level, "read")
            content = self._read_content(meta["owner"], file_id, username)
            if content is None:
                raise FSError("File data is unavailable on all storage servers.")
            return content

    def write_file(self, session_id, file_name, content):
        info = self._validate_session(session_id)
        username = info["username"]
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        with self._queued(info, "WRITE_FILE", file_name) as ctx:
            index = read_json(FILE_INDEX_FILE, {})
            file_id = self._resolve(username, file_name, index)
            if file_id is None:
                raise FSError("File not found.")
            ctx["target"] = file_id
            meta = index[file_id]
            level = self._permission_level(file_id)
            ctx["level"] = level
            self._check_permission(ctx, username, meta["owner"], file_id, level, "write")

            max_bytes = int(self.system_config["max_file_size_bytes"])
            size = len(content.encode("utf-8"))
            if size > max_bytes:
                raise FSError(f"File exceeds the {max_bytes // 1024}KB size limit.")

            with FileLock(f"file_{file_id}", timeout=self._timeout, wait=0.0,
                          message=FILE_BUSY_MESSAGE):
                written = storage.write_replicas(meta["owner"], file_id, content)
                if not written:
                    raise FSError("No storage server is available.")

                def update_entry(idx):
                    if file_id in idx:
                        idx[file_id]["size"] = size
                        idx[file_id]["replicas"] = written
                        idx[file_id]["modified_time"] = time.strftime("%Y-%m-%d %H:%M:%S")

                self._update_json("meta_index", FILE_INDEX_FILE, {}, update_entry)
            return "File written successfully."

    def delete_file(self, session_id, file_name):
        info = self._validate_session(session_id)
        username = info["username"]
        with self._queued(info, "DELETE_FILE", file_name) as ctx:
            index = read_json(FILE_INDEX_FILE, {})
            file_id = self._resolve(username, file_name, index)
            if file_id is None:
                raise FSError("File not found.")
            ctx["target"] = file_id
            meta = index[file_id]
            level = self._permission_level(file_id)
            ctx["level"] = level
            self._check_permission(ctx, username, meta["owner"], file_id, level, "delete")

            with FileLock(f"file_{file_id}", timeout=self._timeout, wait=0.0,
                          message=FILE_BUSY_MESSAGE):
                storage.delete_replicas(meta["owner"], file_id)

                def drop_entry(idx):
                    idx.pop(file_id, None)

                def drop_permission(perms):
                    perms.pop(file_id, None)

                self._update_json("meta_index", FILE_INDEX_FILE, {}, drop_entry)
                self._update_json("meta_permissions", PERMISSIONS_FILE, {}, drop_permission)
            return "File deleted successfully."

    def search(self, session_id, keyword):
        """Search file names across storage server locations. Returns a list of lines."""
        info = self._validate_session(session_id)
        username = info["username"]
        keyword = (keyword or "").strip().lower()
        with self._queued(info, "SEARCH", keyword) as ctx:
            index = read_json(FILE_INDEX_FILE, {})
            perms = read_json(PERMISSIONS_FILE, {})
            results = []
            for file_id in sorted(index):
                meta = index[file_id]
                if keyword not in meta.get("file_name", "").lower():
                    continue
                level = perms.get(file_id, "private")
                if not self._can_access(username, meta["owner"], level, "read"):
                    continue
                locations = [
                    server for server in SERVER_NAMES
                    if os.path.isfile(storage.replica_path(server, meta["owner"], file_id))
                ]
                results.append(
                    f"{meta['file_name']}  owner={meta['owner']}  permission={level}  "
                    f"locations={','.join(locations) or 'none'}"
                )
            return results

    def list_files(self, session_id, owner=None):
        """List the files of a user (default: current user) with replica status."""
        info = self._validate_session(session_id)
        username = info["username"]
        target = owner or username
        with self._queued(info, "LIST_FILES", target) as ctx:
            index = read_json(FILE_INDEX_FILE, {})
            perms = read_json(PERMISSIONS_FILE, {})
            lines = []
            for file_id in sorted(index):
                meta = index[file_id]
                if meta["owner"] != target:
                    continue
                level = perms.get(file_id, "private")
                if not self._can_access(username, target, level, "read"):
                    continue
                states = []
                for server in SERVER_NAMES:
                    present = os.path.isfile(storage.replica_path(server, target, file_id))
                    states.append(f"{server}={'OK' if present else 'MISSING'}")
                lines.append(
                    f"{meta['file_name']}  owner={target}  permission={level}  "
                    f"size={meta.get('size', 0)}  replicas: {', '.join(states)}"
                )
            return lines

    # ------------------------------------------------------------------
    # System operations
    # ------------------------------------------------------------------
    def integrity_check(self):
        """Check every file's existence and replica consistency; repair if possible."""
        index = read_json(FILE_INDEX_FILE, {})
        lines = []
        consistent_count = 0
        for file_id in sorted(index):
            meta = index[file_id]
            owner = meta["owner"]
            contents = storage.replica_contents(owner, file_id)
            expected = storage.majority_content(contents)
            states = []
            for server in SERVER_NAMES:
                if contents[server] is None:
                    state = "MISSING"
                elif contents[server] != expected:
                    state = "MISMATCH"
                else:
                    state = "OK"
                states.append(f"{server}={state}")
            size_ok = expected is not None and len(expected.encode("utf-8")) == int(meta.get("size", 0))
            consistent = expected is not None and size_ok and all(
                value == expected for value in contents.values())

            status = "CONSISTENT" if consistent else "INCONSISTENT"
            if expected is None:
                status = "LOST"
            elif not consistent:
                lock = FileLock(f"file_{file_id}", timeout=self._timeout, wait=0.0)
                if lock.acquire():
                    try:
                        content, recovered = storage.sync_replicas(owner, file_id)
                    finally:
                        lock.release()
                    if content is None:
                        status = "LOST"
                    elif recovered:
                        status = f"RECOVERED ({','.join(recovered)})"
                        log_operation(None, "RECOVER_REPLICA", file_id,
                                      f"RECOVERED {','.join(recovered)}")
                    else:
                        status = "CONSISTENT" if size_ok else "SIZE_MISMATCH"
                else:
                    status = "BUSY (skipped)"

            if consistent:
                consistent_count += 1
            lines.append(f"{file_id}: {status} [{' '.join(states)}] size={meta.get('size', 0)} bytes")

        if not index:
            lines.append("No files to check.")
        else:
            lines.append(f"Checked {len(index)} file(s), {consistent_count} consistent.")
        log_operation(None, "INTEGRITY_CHECK", "-", f"checked={len(index)} consistent={consistent_count}")
        return lines

    def status(self):
        """System status lines: clients, storage servers and file distribution."""
        sessions = self._prune(read_json(SESSIONS_FILE, {}))
        index = read_json(FILE_INDEX_FILE, {})
        max_clients = self.system_config["max_client_count"]
        lines = [f"Active clients: {len(sessions)}/{max_clients}"]
        for session_id in sorted(sessions):
            info = sessions[session_id]
            lines.append(f"  {info.get('client_id')} user={info.get('username')} session={session_id}")
        lines.append("Storage servers:")
        for server in SERVER_NAMES:
            healthy = storage.is_server_healthy(server)
            count = sum(
                1 for fid, meta in index.items()
                if os.path.isfile(storage.replica_path(server, meta["owner"], fid))
            )
            lines.append(f"  {server}: {'ONLINE' if healthy else 'OFFLINE'}, replicas stored: {count}")
        lines.append("File distribution:")
        if not index:
            lines.append("  (no files)")
        for file_id in sorted(index):
            meta = index[file_id]
            locations = [
                server for server in SERVER_NAMES
                if os.path.isfile(storage.replica_path(server, meta["owner"], file_id))
            ]
            lines.append(f"  {meta.get('file_name')} (owner={meta['owner']}) -> "
                         f"{', '.join(locations) or 'none'}")
        return lines

    def config_lines(self):
        """Core configuration parameters as display lines."""
        config = self.system_config
        return [
            f"Storage server count: {config['storage_server_count']}",
            f"Maximum client count: {config['max_client_count']}",
            f"Cache capacity limit: {config['cache_capacity_limit']}",
            f"Operation timeout (seconds): {config['operation_timeout_seconds']}",
        ]

    def init_system(self):
        ensure_base_dirs()
        ensure_config_files()
        log_operation(None, "INIT_SYSTEM", "-", "SUCCESS")
        return "System initialized."

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        self._update_json("meta_index", FILE_INDEX_FILE, {}, lambda idx: idx.clear())
        ensure_base_dirs()
        log_operation(None, "CLEANUP", "-", "SUCCESS")
        return "System cleaned up."
