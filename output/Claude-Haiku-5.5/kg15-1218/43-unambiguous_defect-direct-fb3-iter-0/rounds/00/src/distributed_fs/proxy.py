"""Proxy server: session management, access control, operation routing to storage."""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs import jsonio, locks, oplog, paths, permissions, settings
from distributed_fs.locks import FileLock, LockBusy
from distributed_fs.storage import ReplicaStore, StorageError, digest


class FSError(Exception):
    """User-facing error. str(exc) is the message shown to the user."""


BUSY_FILE_MSG = "File is being written by another process, please retry later."
BUSY_SYS_MSG = "System is busy, please retry later."
MAX_NAME_LENGTH = 255


def _pid_alive(pid):
    """Best-effort check whether a process recorded in a session is still running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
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


class Proxy:
    """Proxy between clients and storage servers."""

    def __init__(self):
        paths.ensure_dirs()
        settings.ensure_config()
        self.system_config = settings.load_system()
        self.store = ReplicaStore(self.system_config)
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))

    # ------------------------------------------------------------ helpers
    def _sessions(self):
        return jsonio.read_json(paths.SESSIONS_FILE, {})

    def _metadata(self):
        return jsonio.read_json(paths.METADATA_FILE, {})

    def _permissions(self):
        return jsonio.read_json(paths.PERMISSIONS_FILE, {})

    def _user(self, session_id):
        session = self._sessions().get(session_id) if session_id else None
        if not session:
            raise FSError("Not logged in. Please login first.")
        return session["username"]

    def _update_json(self, path, lock_name, default, mutate):
        try:
            return settings.update_json(path, default, lock_name, mutate, self.timeout)
        except LockBusy:
            raise FSError(BUSY_SYS_MSG)

    @contextmanager
    def _file_lock(self, file_id):
        """Exclusive write lock on a file; fails immediately if another process holds it."""
        lock = FileLock(f"file_{file_id}", timeout=self.timeout, wait=0)
        try:
            lock.acquire()
        except LockBusy:
            raise FSError(BUSY_FILE_MSG)
        try:
            yield
        finally:
            lock.release()

    @contextmanager
    def _track(self, session_id, user, operation, target):
        """Record the operation in the queue directory and log failures."""
        queue_path = locks.record_request(session_id, user, operation, target)
        try:
            yield
        except Exception as exc:
            locks.update_request(queue_path, "FAILED")
            oplog.log(session_id, user, operation, target, "FAILURE", str(exc))
            raise
        locks.update_request(queue_path, "COMPLETED")

    @staticmethod
    def _validate_name(file_name):
        if (not file_name or file_name in (".", "..") or len(file_name) > MAX_NAME_LENGTH
                or "/" in file_name or "\\" in file_name or "\x00" in file_name):
            raise FSError("Invalid file name.")
        return file_name

    def _resolve(self, user, name):
        """Map a name to a file id: exact id, then the user's own file, then others' files."""
        meta = self._metadata()
        if name in meta:
            return name
        own = f"{user}_{name}"
        if own in meta:
            return own
        for file_id in sorted(meta):
            if meta[file_id].get("name") == name:
                return file_id
        return None

    def _authorize(self, session_id, user, file_id, operation):
        """Verify permission for an operation and log the verification result."""
        meta = self._metadata().get(file_id)
        if meta is None:
            raise FSError("File not found.")
        level = self._permissions().get(file_id, "private")
        ok = permissions.is_allowed(level, meta.get("owner") == user, operation)
        oplog.log(session_id, user, "PERMISSION_CHECK", file_id,
                  "GRANTED" if ok else "DENIED",
                  f"operation={operation} permission={level}")
        if not ok:
            raise FSError("Permission denied.")
        return meta

    def _invalidate(self, file_id):
        """Remove the cached copy of a file from every online client's cache."""
        for session_id in self._sessions():
            try:
                os.remove(os.path.join(paths.cache_dir(session_id), file_id))
            except OSError:
                pass

    # ------------------------------------------------------------ sessions
    def login(self, username, password):
        """Authenticate a user and create a session. Returns the session id."""
        users = settings.load_users()
        if username not in users or users[username] != password:
            oplog.log(None, username, "LOGIN_FAILED", None, "FAILURE", "invalid credentials")
            raise FSError("Login failed: invalid username or password.")

        def mutate(sessions):
            for sid in list(sessions):
                pid = sessions[sid].get("pid") if isinstance(sessions[sid], dict) else None
                if not _pid_alive(pid):
                    del sessions[sid]
            if len(sessions) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            index = 1
            while f"client{index}" in sessions:
                index += 1
            sid = f"client{index}"
            sessions[sid] = {
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return sid

        session_id = self._update_json(paths.SESSIONS_FILE, "sessions", {}, mutate)
        oplog.log(session_id, username, "LOGIN_SUCCESS", None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        user = self._user(session_id)

        def mutate(sessions):
            sessions.pop(session_id, None)

        self._update_json(paths.SESSIONS_FILE, "sessions", {}, mutate)
        oplog.log(session_id, user, "LOGOUT", None, "SUCCESS")

    # ------------------------------------------------------------ file operations
    def check_access(self, session_id, file_name, operation):
        """Resolve a file name and verify permission. Returns the file id."""
        user = self._user(session_id)
        file_id = self._resolve(user, file_name)
        if file_id is None:
            raise FSError("File not found.")
        self._authorize(session_id, user, file_id, operation)
        return file_id

    def create_file(self, session_id, file_name, permission):
        user = self._user(session_id)
        name = self._validate_name(file_name)
        level = (permission or "").lower()
        if level not in permissions.LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = f"{user}_{name}"
        with self._track(session_id, user, "CREATE_FILE", file_id):
            with self._file_lock(file_id):
                if file_id in self._metadata():
                    raise FSError("File already exists.")
                data = b""
                self.store.write_replicas(user, file_id, data)
                entry = {
                    "owner": user,
                    "name": name,
                    "created": time.time(),
                    "size": 0,
                    "sha256": digest(data),
                    "replicas": self.store.replica_servers(),
                }
                self._update_json(paths.METADATA_FILE, "metadata", {},
                                  lambda m: m.__setitem__(file_id, entry))
                self._update_json(paths.PERMISSIONS_FILE, "permissions", {},
                                  lambda p: p.__setitem__(file_id, level))
            oplog.log(session_id, user, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")
        return file_id

    def read_file(self, session_id, file_name):
        """Return the file content as text. Called by the client on cache misses."""
        user = self._user(session_id)
        file_id = self._resolve(user, file_name)
        if file_id is None:
            raise FSError("File not found.")
        with self._track(session_id, user, "READ_FILE", file_id):
            meta = self._authorize(session_id, user, file_id, "read")
            try:
                data, recovered = self.store.read_valid(file_id, meta)
            except StorageError:
                raise FSError("File data unavailable: no valid replica.")
            if recovered:
                oplog.log(session_id, user, "RECOVER_REPLICA", file_id, "SUCCESS",
                          f"servers={','.join(recovered)}")
            oplog.log(session_id, user, "READ_FILE", file_id, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        """Synchronously write content to both replicas. Returns the file id."""
        user = self._user(session_id)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File too large. Maximum size is 500KB.")
        file_id = self._resolve(user, file_name)
        if file_id is None:
            raise FSError("File not found.")
        with self._track(session_id, user, "WRITE_FILE", file_id):
            meta = self._authorize(session_id, user, file_id, "write")
            with self._file_lock(file_id):
                servers = self.store.write_replicas(meta["owner"], file_id, data)
                digest_value = digest(data)

                def mutate(m):
                    entry = m.get(file_id)
                    if entry is not None:
                        entry.update(size=len(data), sha256=digest_value,
                                     updated=time.time(), replicas=servers)

                self._update_json(paths.METADATA_FILE, "metadata", {}, mutate)
            self._invalidate(file_id)
            oplog.log(session_id, user, "WRITE_FILE", file_id, "SUCCESS", f"size={len(data)}")
        return file_id

    def delete_file(self, session_id, file_name):
        user = self._user(session_id)
        file_id = self._resolve(user, file_name)
        if file_id is None:
            raise FSError("File not found.")
        with self._track(session_id, user, "DELETE_FILE", file_id):
            meta = self._authorize(session_id, user, file_id, "delete")
            with self._file_lock(file_id):
                self.store.remove_replicas(meta["owner"], file_id)
                self._update_json(paths.METADATA_FILE, "metadata", {},
                                  lambda m: m.pop(file_id, None))
                self._update_json(paths.PERMISSIONS_FILE, "permissions", {},
                                  lambda p: p.pop(file_id, None))
            self._invalidate(file_id)
            oplog.log(session_id, user, "DELETE_FILE", file_id, "SUCCESS")
        return file_id

    def file_info(self, session_id, file_id):
        """Return details of a file (call after check_access)."""
        self._user(session_id)
        meta = self._metadata().get(file_id)
        if meta is None:
            raise FSError("File not found.")
        return {
            "file_id": file_id,
            "name": meta.get("name", file_id),
            "owner": meta.get("owner"),
            "permission": self._permissions().get(file_id, "private"),
            "size": meta.get("size", 0),
            "created": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(meta.get("created", 0))),
            "replicas": list(meta.get("replicas", [])),
        }

    def list_files(self, session_id, owner=None):
        """List files of a user (default: current user) that the current user may read."""
        user = self._user(session_id)
        owner = owner or user
        if owner not in settings.load_users():
            raise FSError("Unknown user.")
        meta_all = self._metadata()
        perms = self._permissions()
        rows = []
        for file_id in sorted(meta_all):
            meta = meta_all[file_id]
            if meta.get("owner") != owner:
                continue
            level = perms.get(file_id, "private")
            if not permissions.is_allowed(level, owner == user, "read"):
                continue
            rows.append({
                "file_id": file_id,
                "name": meta.get("name", file_id),
                "owner": owner,
                "permission": level,
                "size": meta.get("size", 0),
                "replicas": self.store.replica_status(file_id, meta),
            })
        return rows

    def search(self, session_id, keyword):
        """Search readable files by name. Cache status is added by the client."""
        user = self._user(session_id)
        needle = keyword.lower()
        meta_all = self._metadata()
        perms = self._permissions()
        rows = []
        for file_id in sorted(meta_all):
            meta = meta_all[file_id]
            name = meta.get("name", file_id)
            if needle not in name.lower() and needle not in file_id.lower():
                continue
            level = perms.get(file_id, "private")
            if not permissions.is_allowed(level, meta.get("owner") == user, "read"):
                continue
            replicas = self.store.replica_status(file_id, meta)
            rows.append({
                "file_id": file_id,
                "name": name,
                "owner": meta.get("owner"),
                "permission": level,
                "size": meta.get("size", 0),
                "replicas": replicas,
            })
        oplog.log(session_id, user, "SEARCH", keyword, "SUCCESS", f"matches={len(rows)}")
        return rows

    # ------------------------------------------------------------ system operations
    def integrity_check(self, session_id):
        """Check existence and content integrity of every file; repair when possible."""
        user = self._user(session_id)
        results = []
        for file_id, meta in sorted(self._metadata().items()):
            try:
                with FileLock(f"file_{file_id}", timeout=self.timeout, wait=0):
                    results.append(self.store.check_file(file_id, meta))
            except LockBusy:
                results.append({"file_id": file_id, "status": "BUSY", "replicas": {}, "elapsed": 0})
        oplog.log(session_id, user, "INTEGRITY_CHECK", None, "SUCCESS", f"files={len(results)}")
        return results

    def status(self):
        """Return active clients, storage server status and file distribution."""
        sessions = self._sessions()
        active = []
        for sid in sorted(sessions):
            info = sessions[sid] if isinstance(sessions[sid], dict) else {}
            active.append({
                "client_id": sid,
                "username": info.get("username"),
                "status": info.get("status", "online"),
                "pid": info.get("pid"),
                "login_time": info.get("login_time"),
            })
        meta_all = self._metadata()
        perms = self._permissions()
        server_state = self.store.server_status()
        servers = {}
        for server in self.store.servers:
            count = sum(1 for m in meta_all.values() if server in m.get("replicas", []))
            servers[server] = {"status": server_state[server], "files": count}
        distribution = []
        for file_id in sorted(meta_all):
            meta = meta_all[file_id]
            distribution.append({
                "file_id": file_id,
                "owner": meta.get("owner"),
                "permission": perms.get(file_id, "private"),
                "replicas": self.store.replica_status(file_id, meta),
            })
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "servers": servers,
            "distribution": distribution,
        }

    def config(self):
        return {
            "storage_servers": len(self.store.servers),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config.get("cache_size", 5)),
            "operation_timeout": self.timeout,
        }

    def init_system(self):
        """Create the directory structure and default configuration."""
        paths.ensure_dirs()
        settings.ensure_config()
        return True

    def cleanup(self):
        """Delete user data: contents of servers/, clients/ and logs/.

        Configuration files in config/ are preserved; file permission records
        are reset because they describe the deleted user data.
        """
        for folder in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(folder):
                continue
            for entry in os.listdir(folder):
                full = os.path.join(folder, entry)
                try:
                    if os.path.isdir(full) and not os.path.islink(full):
                        shutil.rmtree(full, ignore_errors=True)
                    else:
                        os.remove(full)
                except OSError:
                    pass
        paths.ensure_dirs()
        self._update_json(paths.PERMISSIONS_FILE, "permissions", {}, lambda p: p.clear())
        return True
