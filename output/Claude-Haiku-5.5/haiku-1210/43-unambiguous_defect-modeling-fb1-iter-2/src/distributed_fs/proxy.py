"""Proxy layer: authentication, sessions, permission checks, replication and logging."""

import os
import re
import shutil
import time
import uuid

from distributed_fs import config_manager
from distributed_fs import logger
from distributed_fs import metadata
from distributed_fs import operation_queue
from distributed_fs import permissions
from distributed_fs.errors import FSError
from distributed_fs.filelock import resource_lock
from distributed_fs.invalidation import touch_stamp
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    SESSIONS_FILE,
    ensure_base_dirs,
)
from distributed_fs.storage import (
    STATE_LOST,
    STATE_REPAIRED,
    STATE_UNAVAILABLE,
    StorageManager,
    checksum,
)

FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
PERMISSION_DENIED = "Permission denied."
BUSY_MESSAGE = "File is being written by another process, please retry later."
METADATA_BUSY = "Metadata is busy, please retry later."
SESSIONS_BUSY = "Session store is busy, please retry later."


def _pid_alive(pid):
    if not isinstance(pid, int):
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _listdir(path):
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


def _clear_directory(path):
    for entry in _listdir(path):
        target = os.path.join(path, entry)
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target)
            else:
                os.remove(target)
        except OSError:
            pass


def _failure_verification(error):
    return "DENIED" if str(error) == PERMISSION_DENIED else "N/A"


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        config_manager.ensure_config_files()
        self.system_config = config_manager.load_system_config()
        ensure_base_dirs(self.system_config["storage_servers"])
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.timeout = int(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))

    # ------------------------------------------------------------------ helpers

    def _sessions_lock(self):
        return resource_lock("sessions", "proxy", self.timeout, 5.0, SESSIONS_BUSY)

    def _metadata_lock(self):
        return resource_lock("metadata", "proxy", self.timeout, 5.0, METADATA_BUSY)

    def _file_lock(self, file_id, user):
        return resource_lock(f"file:{file_id}", user, self.timeout, 0.0, BUSY_MESSAGE)

    def _update_metadata(self, mutate):
        """Run mutate(index, levels) under the metadata lock and persist both tables."""
        with self._metadata_lock():
            index = metadata.load_index()
            levels = metadata.load_permissions()
            result = mutate(index, levels)
            metadata.save_index(index)
            metadata.save_permissions(levels)
            return result

    def _prune_sessions(self, sessions):
        return {
            sid: info for sid, info in sessions.items()
            if isinstance(info, dict) and _pid_alive(info.get("pid"))
        }

    def _get_session(self, session_id):
        if not session_id:
            raise FSError("Please log in first.")
        sessions = read_json(SESSIONS_FILE, {})
        session = sessions.get(session_id) if isinstance(sessions, dict) else None
        if not session or session.get("login_status") != "online":
            raise FSError("Session is not valid. Please log in again.")
        return session

    def _validate_name(self, file_name):
        if not isinstance(file_name, str) or not FILE_NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")

    def _check_permission(self, user, operation, file_id, owner, level):
        granted = permissions.check_access(user, owner, level, operation)
        logger.log_permission_check(user, operation, file_id, level, granted)
        if not granted:
            raise FSError(PERMISSION_DENIED)

    def _recover(self, file_id, meta):
        """Repair replicas of one file and keep the replica list in the index accurate."""
        states = self.storage.recover(meta["owner"], file_id, meta["checksum"])
        healthy = [s for s in self.storage.server_names if states.get(s) in ("ok", "repaired")]
        if healthy != meta.get("replicas"):
            def mutate(index, levels):
                if file_id in index:
                    index[file_id]["replicas"] = healthy
            self._update_metadata(mutate)
        repaired = [s for s, st in states.items() if st == STATE_REPAIRED]
        if repaired:
            logger.log_operation("system", "RECOVER_REPLICA", file_id,
                                 f"REPAIRED: {', '.join(repaired)}")
        return states

    # ------------------------------------------------------------ session api

    def login(self, username, password):
        """Authenticate and create a session. Returns the session id."""
        if not username or not password or not config_manager.authenticate(username, password):
            logger.log_operation(username or "-", "LOGIN_FAILED", "-", "FAILED: invalid credentials")
            raise FSError("Invalid username or password.")
        with self._sessions_lock():
            sessions = self._prune_sessions(read_json(SESSIONS_FILE, {}))
            online = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(online) >= int(self.system_config["max_clients"]):
                write_json(SESSIONS_FILE, sessions)
                logger.log_operation(username, "LOGIN_FAILED", "-", "FAILED: maximum clients reached")
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            pid = os.getpid()
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": f"client_{pid}",
                "pid": pid,
                "username": username,
                "login_status": "online",
                "login_time": time.time(),
            }
            write_json(SESSIONS_FILE, sessions)
        logger.log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._get_session(session_id)
        with self._sessions_lock():
            sessions = self._prune_sessions(read_json(SESSIONS_FILE, {}))
            sessions.pop(session_id, None)
            write_json(SESSIONS_FILE, sessions)
        logger.log_operation(session["username"], "LOGOUT", "-", "SUCCESS")
        return "Logged out successfully."

    # -------------------------------------------------------------- file api

    def create_file(self, session_id, file_name, permission="private"):
        session = self._get_session(session_id)
        user = session["username"]
        file_id = f"{user}_{file_name}"
        queue_path = operation_queue.enqueue(session["client_id"], "CREATE_FILE", file_name)
        status = "FAILED"
        try:
            self._validate_name(file_name)
            if permission not in permissions.LEVELS:
                raise FSError("Invalid permission. Use full, writable, readonly or private.")
            with self._file_lock(file_id, user):
                if file_id in metadata.load_index():
                    raise FSError("File already exists.")
                written = self.storage.write_replicas(user, file_id, b"")
                now = time.time()

                def mutate(index, levels):
                    index[file_id] = {
                        "file_name": file_name,
                        "owner": user,
                        "size": 0,
                        "checksum": checksum(b""),
                        "created_at": now,
                        "modified_at": now,
                        "replicas": written,
                    }
                    levels[file_id] = {"owner": user, "level": permission}

                self._update_metadata(mutate)
            touch_stamp(file_name)
            logger.log_operation(user, "CREATE_FILE", file_id, "SUCCESS", permission, "GRANTED")
            status = "COMPLETED"
            return "File created successfully."
        except FSError as error:
            logger.log_operation(user, "CREATE_FILE", file_id, f"FAILED: {error}",
                                 permission, _failure_verification(error))
            raise
        finally:
            operation_queue.complete(queue_path, status)

    def read_file(self, session_id, file_name):
        session = self._get_session(session_id)
        user = session["username"]
        queue_path = operation_queue.enqueue(session["client_id"], "READ_FILE", file_name)
        status = "FAILED"
        file_id, level = None, "N/A"
        try:
            index = metadata.load_index()
            levels = metadata.load_permissions()
            file_id = metadata.resolve_file(user, file_name, index)
            if file_id is None:
                raise FSError("File not found.")
            meta = index[file_id]
            level = metadata.file_level(levels, file_id)
            self._check_permission(user, "read", file_id, meta["owner"], level)
            data = self.storage.read_verified(meta["owner"], file_id, meta["checksum"])
            if data is None:
                raise FSError("No valid replica is available.")
            self._recover(file_id, meta)
            logger.log_operation(user, "READ_FILE", file_id, "SUCCESS", level, "GRANTED")
            status = "COMPLETED"
            return data.decode("utf-8", errors="replace")
        except FSError as error:
            logger.log_operation(user, "READ_FILE", file_id or file_name, f"FAILED: {error}",
                                 level, _failure_verification(error))
            raise
        finally:
            operation_queue.complete(queue_path, status)

    def write_file(self, session_id, file_name, content):
        session = self._get_session(session_id)
        user = session["username"]
        queue_path = operation_queue.enqueue(session["client_id"], "WRITE_FILE", file_name)
        status = "FAILED"
        file_id, level = None, "N/A"
        try:
            if not isinstance(content, str):
                raise FSError("Content must be text.")
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise FSError(f"File exceeds the {self.max_file_size // 1024}KB size limit.")
            index = metadata.load_index()
            levels = metadata.load_permissions()
            file_id = metadata.resolve_file(user, file_name, index)
            if file_id is None:
                raise FSError("File not found.")
            meta = index[file_id]
            level = metadata.file_level(levels, file_id)
            self._check_permission(user, "write", file_id, meta["owner"], level)
            with self._file_lock(file_id, user):
                # Synchronous write to every healthy replica.
                written = self.storage.write_replicas(meta["owner"], file_id, data)

                def mutate(index, levels):
                    entry = index.get(file_id)
                    if entry is None:
                        raise FSError("File not found.")
                    entry.update({
                        "size": len(data),
                        "checksum": checksum(data),
                        "modified_at": time.time(),
                        "replicas": written,
                    })

                self._update_metadata(mutate)
            touch_stamp(file_name)
            logger.log_operation(user, "WRITE_FILE", file_id, "SUCCESS", level, "GRANTED")
            status = "COMPLETED"
            return "File written successfully."
        except FSError as error:
            logger.log_operation(user, "WRITE_FILE", file_id or file_name, f"FAILED: {error}",
                                 level, _failure_verification(error))
            raise
        finally:
            operation_queue.complete(queue_path, status)

    def delete_file(self, session_id, file_name):
        session = self._get_session(session_id)
        user = session["username"]
        queue_path = operation_queue.enqueue(session["client_id"], "DELETE_FILE", file_name)
        status = "FAILED"
        file_id, level = None, "N/A"
        try:
            index = metadata.load_index()
            levels = metadata.load_permissions()
            file_id = metadata.resolve_file(user, file_name, index)
            if file_id is None:
                raise FSError("File not found.")
            meta = index[file_id]
            level = metadata.file_level(levels, file_id)
            self._check_permission(user, "delete", file_id, meta["owner"], level)
            with self._file_lock(file_id, user):
                self.storage.delete_replicas(meta["owner"], file_id)

                def mutate(index, levels):
                    index.pop(file_id, None)
                    levels.pop(file_id, None)

                self._update_metadata(mutate)
            touch_stamp(file_name)
            logger.log_operation(user, "DELETE_FILE", file_id, "SUCCESS", level, "GRANTED")
            status = "COMPLETED"
            return "File deleted successfully."
        except FSError as error:
            logger.log_operation(user, "DELETE_FILE", file_id or file_name, f"FAILED: {error}",
                                 level, _failure_verification(error))
            raise
        finally:
            operation_queue.complete(queue_path, status)

    def search_files(self, session_id, keyword):
        """Search every healthy storage server location for files whose name contains keyword."""
        session = self._get_session(session_id)
        user = session["username"]
        index = metadata.load_index()
        levels = metadata.load_permissions()
        needle = str(keyword).lower()
        found = {}
        for server in self.storage.server_names:
            if not self.storage.is_healthy(server):
                continue
            base = self.storage.server_path(server)
            for owner_name in _listdir(base):
                owner_dir = os.path.join(base, owner_name)
                if not os.path.isdir(owner_dir):
                    continue
                for file_id in _listdir(owner_dir):
                    if file_id in index and needle in index[file_id]["file_name"].lower():
                        found.setdefault(file_id, set()).add(server)
        results = []
        for file_id in sorted(found, key=lambda f: index[f]["file_name"]):
            meta = index[file_id]
            level = metadata.file_level(levels, file_id)
            if not permissions.check_access(user, meta["owner"], level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": level,
                "locations": sorted(found[file_id]),
            })
        logger.log_operation(user, "SEARCH_FILES", keyword, f"SUCCESS: {len(results)} match(es)")
        return results

    def list_files(self, session_id, owner=None):
        """List files of owner (default: the current user) with their replica distribution."""
        session = self._get_session(session_id)
        user = session["username"]
        target_owner = owner or user
        index = metadata.load_index()
        levels = metadata.load_permissions()
        rows = []
        for file_id in sorted(index):
            meta = index[file_id]
            if meta["owner"] != target_owner:
                continue
            level = metadata.file_level(levels, file_id)
            if not permissions.check_access(user, meta["owner"], level, "read"):
                continue
            rows.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": level,
                "size": meta.get("size", 0),
                "distribution": self.storage.inspect(meta["owner"], file_id, meta["checksum"]),
            })
        logger.log_operation(user, "LIST_FILES", target_owner, f"SUCCESS: {len(rows)} file(s)")
        return rows

    def integrity_check(self, session_id):
        """Verify existence and content of every replica, repairing what can be repaired."""
        session = self._get_session(session_id)
        user = session["username"]
        index = metadata.load_index()
        results = []
        for file_id in sorted(index):
            meta = index[file_id]
            states = self._recover(file_id, meta)
            values = set(states.values())
            if STATE_LOST in values:
                overall = "LOST"
            elif STATE_UNAVAILABLE in values:
                overall = "DEGRADED"
            elif STATE_REPAIRED in values:
                overall = "REPAIRED"
            else:
                overall = "CONSISTENT"
            results.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "replicas": states,
                "status": overall,
            })
        logger.log_operation(user, "INTEGRITY_CHECK", "all", f"SUCCESS: {len(results)} file(s) checked")
        return results

    # ----------------------------------------------------------- system api

    def system_status(self):
        """Return active clients, storage server health and file distribution."""
        sessions = read_json(SESSIONS_FILE, {})
        active = []
        if isinstance(sessions, dict):
            for info in sessions.values():
                if isinstance(info, dict) and info.get("login_status") == "online" and _pid_alive(info.get("pid")):
                    active.append({
                        "client_id": info.get("client_id"),
                        "username": info.get("username"),
                        "pid": info.get("pid"),
                        "login_time": info.get("login_time", 0),
                    })
        active.sort(key=lambda row: row["login_time"])
        index = metadata.load_index()
        files = {
            file_id: {
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "replicas": list(meta.get("replicas", [])),
            }
            for file_id, meta in sorted(index.items())
        }
        return {
            "active_clients": active,
            "servers": self.storage.health_report(),
            "files": files,
        }

    def get_config(self):
        servers = list(self.system_config["storage_servers"])
        return {
            "storage_servers": servers,
            "storage_server_count": len(servers),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.timeout,
            "max_file_size": self.max_file_size,
        }

    def init_system(self):
        ensure_base_dirs(self.system_config["storage_servers"])
        config_manager.ensure_config_files()
        logger.log_operation("system", "INIT_SYSTEM", "-", "SUCCESS")
        return "System initialized."

    def cleanup_system(self):
        """Delete user data in servers/, clients/ and logs/. Configuration is preserved."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_base_dirs(self.system_config["storage_servers"])
        with self._metadata_lock():
            metadata.save_index({})
            metadata.save_permissions({})
        logger.log_operation("system", "CLEANUP", "all", "SUCCESS")
        return "System cleaned up."
