"""Proxy server: sessions, permissions, metadata, replicas, recovery and logging."""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs.config import ensure_config_files, load_system_config
from distributed_fs.errors import FSError, PermissionDenied
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.logger import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.paths import (
    CLIENTS_DIR,
    FILE_META_FILE,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    USERS_FILE,
    ensure_base_dirs,
)
from distributed_fs.permissions import PERMISSION_LEVELS, check_access
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager, checksum_of

FILE_BUSY_MESSAGE = "File is being written by another process, please retry later."
META_BUSY_MESSAGE = "Metadata is busy, please retry later."
_INVALID_CHARS = set('/\\:*?"<>|')


def validate_file_name(name):
    if (not name or name in (".", "..")
            or any(ch in _INVALID_CHARS for ch in name)
            or any(ch.isspace() for ch in name)):
        raise FSError("Invalid file name.")


class Proxy:
    """Central coordinator. Every file operation is verified against the session."""

    def __init__(self):
        ensure_config_files()
        ensure_base_dirs()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.storage = StorageManager(
            self.system_config.get("storage_servers", ["server1", "server2"]),
            int(self.system_config.get("replicas", 2)),
        )
        self.sessions = SessionManager(stale_after=self.timeout)

    # ----------------------------------------------------------- locking helpers
    @contextmanager
    def _locked(self, resource, wait, message):
        lock = FileLock(resource, wait=wait, stale_after=self.timeout)
        if not lock.acquire():
            raise FSError(message)
        try:
            yield
        finally:
            lock.release()

    def _file_lock(self, key):
        return self._locked(f"file_{key}", 0.0, FILE_BUSY_MESSAGE)

    def _meta_lock(self):
        return self._locked("metadata", 5.0, META_BUSY_MESSAGE)

    # ----------------------------------------------------------- state helpers
    def _session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    @staticmethod
    def _load_meta():
        meta = read_json(FILE_META_FILE, {})
        return meta if isinstance(meta, dict) else {}

    @staticmethod
    def _load_perms():
        perms = read_json(PERMISSIONS_FILE, {})
        return perms if isinstance(perms, dict) else {}

    @staticmethod
    def _save_meta(meta):
        write_json(FILE_META_FILE, meta)

    @staticmethod
    def _save_perms(perms):
        write_json(PERMISSIONS_FILE, perms)

    @staticmethod
    def _resolve(meta, user, file_name):
        """Prefer the current user's file, otherwise another user's file with that name."""
        own = f"{user}_{file_name}"
        if own in meta:
            return own
        candidates = sorted(k for k, v in meta.items() if v.get("name") == file_name)
        return candidates[0] if candidates else None

    def _verify(self, user, owner, key, level, operation):
        granted = check_access(user, owner, level, operation)
        log_operation(user, "PERMISSION_CHECK", key,
                      "GRANTED" if granted else "DENIED",
                      f"operation={operation} permission={level}")
        if not granted:
            raise PermissionDenied("Permission denied.")

    def _collect_replicas(self, key, info):
        """Return (statuses, good_bytes). good_bytes is None if no valid copy exists."""
        statuses = {}
        good = None
        owner = info["owner"]
        for server in info.get("replicas", []):
            data = self.storage.read_replica(server, owner, key)
            if data is None:
                statuses[server] = "missing"
            elif checksum_of(data) != info.get("checksum"):
                statuses[server] = "corrupted"
            else:
                statuses[server] = "ok"
                if good is None:
                    good = data
        return statuses, good

    def _recover(self, key, info):
        """Repair damaged replicas from a valid copy under the file lock.

        Returns (statuses, repaired_servers), or None if the file is busy.
        """
        lock = FileLock(f"file_{key}", wait=0.0, stale_after=self.timeout)
        if not lock.acquire():
            return None
        try:
            statuses, good = self._collect_replicas(key, info)
            if good is None or all(v == "ok" for v in statuses.values()):
                return statuses, []
            repaired = []
            for server, state in statuses.items():
                if state != "ok" and self.storage.write_replica(server, info["owner"], key, good):
                    statuses[server] = "repaired"
                    repaired.append(server)
            return statuses, repaired
        finally:
            lock.release()

    def _mutate(self, session, operation, key, action):
        """Run a modifying action under the file lock with queue bookkeeping."""
        queue = OperationQueue(session["client_id"])
        queue_path = queue.enqueue(operation, key, session["username"])
        try:
            with self._file_lock(key):
                result = action()
        except Exception as exc:
            queue.set_status(queue_path, "failed")
            log_operation(session["username"], operation, key, "FAILED", str(exc))
            raise
        queue.set_status(queue_path, "done")
        return result

    # ----------------------------------------------------------- sessions
    def login(self, username, password):
        users = read_json(USERS_FILE, {})
        record = users.get(username) if isinstance(users, dict) else None
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.login(username, self.max_clients)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.logout(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS", f"session={session_id}")

    # ----------------------------------------------------------- file operations
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        key = f"{user}_{file_name}"
        self.storage.ensure_servers()
        data = b""
        servers = list(self.storage.replica_servers)

        def action():
            with self._meta_lock():
                meta = self._load_meta()
                if key in meta:
                    raise FSError("File already exists.")
                written = [s for s in servers if self.storage.write_replica(s, user, key, data)]
                if not written:
                    raise FSError("No storage server is available.")
                meta[key] = {
                    "owner": user,
                    "name": file_name,
                    "size": 0,
                    "created": time.time(),
                    "checksum": checksum_of(data),
                    "replicas": servers,
                }
                perms = self._load_perms()
                perms[key] = permission
                self._save_meta(meta)
                self._save_perms(perms)
            return None

        self._mutate(session, "CREATE_FILE", key, action)
        log_operation(user, "CREATE_FILE", key, "SUCCESS", f"permission={permission}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        meta = self._load_meta()
        key = self._resolve(meta, user, file_name)
        if key is None:
            log_operation(user, "READ_FILE", file_name, "FAILED", "file not found")
            raise FSError("File not found.")
        info = meta[key]
        level = self._load_perms().get(key, "private")
        try:
            self._verify(user, info["owner"], key, level, "read")
        except PermissionDenied:
            log_operation(user, "READ_FILE", key, "FAILED", "permission denied")
            raise
        self.storage.ensure_servers()
        statuses, good = self._collect_replicas(key, info)
        if good is None:
            log_operation(user, "READ_FILE", key, "FAILED", "no valid replica")
            raise FSError("No valid replica available.")
        if any(state != "ok" for state in statuses.values()):
            recovered = self._recover(key, info)
            if recovered and recovered[1]:
                log_operation(user, "RECOVERY", key, "RECOVERED",
                              f"restored replicas: {', '.join(recovered[1])}")
        log_operation(user, "READ_FILE", key, "SUCCESS", f"size={len(good)}")
        return good.decode("utf-8")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError(f"File exceeds the size limit of {self.max_file_size // 1024}KB.")
        meta = self._load_meta()
        key = self._resolve(meta, user, file_name)
        if key is None:
            log_operation(user, "WRITE_FILE", file_name, "FAILED", "file not found")
            raise FSError("File not found.")
        info = meta[key]
        level = self._load_perms().get(key, "private")
        self._verify(user, info["owner"], key, level, "write")
        self.storage.ensure_servers()

        def action():
            checksum = checksum_of(data)
            written = [s for s in info["replicas"]
                       if self.storage.write_replica(s, info["owner"], key, data)]
            if not written:
                raise FSError("No storage server is available.")
            with self._meta_lock():
                current = self._load_meta()
                if key in current:
                    current[key].update(size=len(data), checksum=checksum, updated=time.time())
                    self._save_meta(current)
            return None

        self._mutate(session, "WRITE_FILE", key, action)
        log_operation(user, "WRITE_FILE", key, "SUCCESS", f"size={len(data)}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        meta = self._load_meta()
        key = self._resolve(meta, user, file_name)
        if key is None:
            log_operation(user, "DELETE_FILE", file_name, "FAILED", "file not found")
            raise FSError("File not found.")
        info = meta[key]
        level = self._load_perms().get(key, "private")
        self._verify(user, info["owner"], key, level, "delete")

        def action():
            for server in info["replicas"]:
                self.storage.remove_replica(server, info["owner"], key)
            with self._meta_lock():
                current = self._load_meta()
                current.pop(key, None)
                self._save_meta(current)
                perms = self._load_perms()
                perms.pop(key, None)
                self._save_perms(perms)
            return None

        self._mutate(session, "DELETE_FILE", key, action)
        log_operation(user, "DELETE_FILE", key, "SUCCESS", "")
        return "File deleted successfully."

    def list_files(self, session_id):
        session = self._session(session_id)
        user = session["username"]
        meta = self._load_meta()
        perms = self._load_perms()
        rows = []
        for key in sorted(meta):
            info = meta[key]
            if info.get("owner") != user:
                continue
            statuses, _ = self._collect_replicas(key, info)
            rows.append({
                "key": key,
                "name": info.get("name", key),
                "owner": user,
                "permission": perms.get(key, "private"),
                "size": info.get("size", 0),
                "replicas": statuses,
            })
        log_operation(user, "LIST_FILES", "-", "SUCCESS", f"count={len(rows)}")
        return rows

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        meta = self._load_meta()
        perms = self._load_perms()
        needle = keyword.lower()
        rows = []
        for key in sorted(meta):
            info = meta[key]
            name = info.get("name", key)
            if needle not in name.lower():
                continue
            level = perms.get(key, "private")
            if not check_access(user, info["owner"], level, "read"):
                continue
            locations = [s for s in info.get("replicas", [])
                         if self.storage.replica_exists(s, info["owner"], key)]
            rows.append({
                "key": key,
                "name": name,
                "owner": info["owner"],
                "permission": level,
                "locations": locations,
            })
        log_operation(user, "SEARCH", keyword, "SUCCESS", f"matches={len(rows)}")
        return rows

    def integrity_check(self, session_id):
        session = self._session(session_id)
        user = session["username"]
        meta = self._load_meta()
        rows = []
        for key in sorted(meta):
            info = meta[key]
            recovered = self._recover(key, info)
            if recovered is None:
                statuses, _ = self._collect_replicas(key, info)
                verdict = "skipped (file is being written)"
            else:
                statuses, repaired = recovered
                bad = [s for s, v in statuses.items() if v not in ("ok", "repaired")]
                if bad:
                    verdict = "unrecoverable"
                elif repaired:
                    verdict = "repaired"
                else:
                    verdict = "consistent"
            rows.append({
                "key": key,
                "name": info.get("name", key),
                "owner": info.get("owner"),
                "replicas": statuses,
                "result": verdict,
            })
        log_operation(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(rows)}")
        return rows

    # ----------------------------------------------------------- system operations
    def system_status(self):
        clients = self.sessions.active_sessions()
        servers = {s: ("online" if self.storage.health(s) else "offline")
                   for s in self.storage.server_names}
        meta = self._load_meta()
        files = []
        for key in sorted(meta):
            info = meta[key]
            distribution = {
                s: ("present" if self.storage.replica_exists(s, info["owner"], key) else "absent")
                for s in info.get("replicas", [])
            }
            files.append({
                "key": key,
                "name": info.get("name", key),
                "owner": info.get("owner"),
                "replicas": distribution,
            })
        return {"clients": clients, "servers": servers, "files": files}

    def get_config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_config_files()
        ensure_base_dirs()
        self.storage.ensure_servers()
        log_operation(None, "INIT", "-", "SUCCESS", "system initialized")
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                full = os.path.join(directory, entry)
                if os.path.isdir(full) and not os.path.islink(full):
                    shutil.rmtree(full, ignore_errors=True)
                else:
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        with self._meta_lock():
            self._save_meta({})
            self._save_perms({})
        ensure_base_dirs()
        log_operation(None, "CLEANUP", "-", "SUCCESS", "user data removed")
        return "System cleaned up."
