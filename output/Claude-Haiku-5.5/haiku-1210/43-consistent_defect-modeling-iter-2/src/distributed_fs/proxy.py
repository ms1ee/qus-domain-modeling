"""Proxy server: authentication, permission checks, locking and orchestration."""
import os
import shutil

from distributed_fs import oplog
from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.opqueue import OperationQueue
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_layout
from distributed_fs.permissions import PermissionStore, is_allowed, normalize_level
from distributed_fs.sessions import SessionStore
from distributed_fs.settings import ensure_config_files, load_system_config, load_users
from distributed_fs.storage import StorageCluster, validate_file_name

BUSY_MESSAGE = "File is being written by another process. Please retry later."


def _clear_directory(directory):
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
    """Coordinates client requests with storage servers."""

    def __init__(self):
        ensure_layout()
        ensure_config_files()
        self.system_config = load_system_config()
        self.max_file_size = self.system_config["max_file_size"]
        self.lock_timeout = self.system_config["operation_timeout"]
        self.sessions = SessionStore(self.system_config["max_clients"])
        self.permissions = PermissionStore()
        self.cluster = StorageCluster(
            self.system_config["storage_servers"],
            self.system_config["replication_factor"],
        )
        self.queue = OperationQueue()

    # ----- helpers -------------------------------------------------------
    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise DFSError("Not logged in.")
        return session

    def _check(self, username, operation, owner, file_id):
        level = self.permissions.get(file_id)
        allowed = is_allowed(level, operation, username == owner)
        oplog.log(username, "PERMISSION_CHECK:" + operation, file_id, level,
                  "GRANTED" if allowed else "DENIED")
        if not allowed:
            raise DFSError("Permission denied.")
        return level

    def _resolve(self, username, file_name):
        validate_file_name(file_name)
        owner = self.cluster.find_owner(file_name, username)
        if owner is None:
            raise DFSError("File not found.")
        return owner, "%s_%s" % (owner, file_name)

    def _acquire_write(self, file_id):
        lock = FileLock(file_id, self.lock_timeout)
        if not lock.try_acquire(wait_seconds=0):
            raise DFSError(BUSY_MESSAGE)
        return lock

    def _heal(self, user, owner, file_id):
        """Repair inconsistent replicas under the file lock."""
        lock = FileLock(file_id, self.lock_timeout)
        if not lock.try_acquire(wait_seconds=5):
            return []
        try:
            recovered = self.cluster.repair(owner, file_id)
        finally:
            lock.release()
        if recovered:
            oplog.log(user, "RECOVER_REPLICA", file_id, None,
                      "RESTORED on " + ",".join(recovered))
        return recovered

    # ----- session operations -------------------------------------------
    def login(self, username, password, client_id=None):
        client_id = client_id or "client_%d" % os.getpid()
        users = load_users()
        if username not in users or users[username] != password:
            oplog.log(username, "LOGIN_FAILED", None, None, "INVALID_CREDENTIALS")
            raise DFSError("Invalid username or password.")
        try:
            session_id = self.sessions.register(username, client_id, os.getpid())
        except DFSError as exc:
            oplog.log(username, "LOGIN_FAILED", None, None, str(exc))
            raise
        oplog.log(username, "LOGIN_SUCCESS", None, None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        oplog.log(session["username"], "LOGOUT", None, None, "SUCCESS")

    # ----- file operations ----------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        validate_file_name(file_name)
        level = normalize_level(permission)
        if level is None:
            raise DFSError("Invalid permission. Use writable, readonly, private or shared.")
        file_id = "%s_%s" % (username, file_name)
        lock = self._acquire_write(file_id)
        try:
            if self.cluster.exists(username, file_id):
                raise DFSError("File already exists.")
            entry = self.queue.submit(file_id, session["client_id"], "CREATE_FILE")
            self.cluster.write_replicas(username, file_id, b"")
            self.permissions.set(file_id, level)
            self.queue.complete(file_id, entry)
        finally:
            lock.release()
        oplog.log(username, "CREATE_FILE", file_id, level, "SUCCESS")

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        owner, file_id = self._resolve(username, file_name)
        level = self._check(username, "read", owner, file_id)
        content, states = self.cluster.load(owner, file_id)
        if content is None:
            raise DFSError("File not found.")
        if not self.cluster.is_consistent(states):
            self._heal(username, owner, file_id)
        oplog.log(username, "READ_FILE", file_id, level, "SUCCESS")
        return content.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise DFSError("File exceeds the 500KB limit.")
        owner, file_id = self._resolve(username, file_name)
        level = self._check(username, "write", owner, file_id)
        lock = self._acquire_write(file_id)
        try:
            entry = self.queue.submit(file_id, session["client_id"], "WRITE_FILE")
            self.cluster.write_replicas(owner, file_id, data)
            self.queue.complete(file_id, entry)
        finally:
            lock.release()
        oplog.log(username, "WRITE_FILE", file_id, level, "SUCCESS")

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        owner, file_id = self._resolve(username, file_name)
        level = self._check(username, "delete", owner, file_id)
        lock = self._acquire_write(file_id)
        try:
            entry = self.queue.submit(file_id, session["client_id"], "DELETE_FILE")
            self.cluster.delete_replicas(owner, file_id)
            self.permissions.remove(file_id)
            self.queue.complete(file_id, entry)
        finally:
            lock.release()
        oplog.log(username, "DELETE_FILE", file_id, level, "SUCCESS")

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        username = session["username"]
        needle = keyword.lower()
        results = []
        for file_id, (owner, servers) in self.cluster.file_locations().items():
            name = file_id[len(owner) + 1:]
            if needle not in name.lower():
                continue
            level = self.permissions.get(file_id)
            if not is_allowed(level, "read", owner == username):
                continue
            results.append({
                "file_name": name,
                "owner": owner,
                "file_id": file_id,
                "permission": level,
                "servers": list(servers),
            })
        results.sort(key=lambda item: (item["owner"], item["file_name"]))
        oplog.log(username, "SEARCH_FILES", keyword, None, "%d matches" % len(results))
        return results

    def list_files(self, session_id, target_user=None):
        session = self._session(session_id)
        username = session["username"]
        target = target_user or username
        results = []
        for file_id, (owner, _servers) in self.cluster.file_locations().items():
            if owner != target:
                continue
            level = self.permissions.get(file_id)
            if not is_allowed(level, "read", owner == username):
                continue
            content, states = self.cluster.load(owner, file_id)
            results.append({
                "file_name": file_id[len(owner) + 1:],
                "file_id": file_id,
                "owner": owner,
                "permission": level,
                "size": len(content) if content is not None else 0,
                "replicas": dict(states),
            })
        results.sort(key=lambda item: item["file_name"])
        oplog.log(username, "LIST_FILES", target, None, "%d files" % len(results))
        return results

    def integrity_check(self, session_id):
        session = self._session(session_id)
        username = session["username"]
        results = []
        for file_id, (owner, _servers) in sorted(self.cluster.file_locations().items()):
            content, states = self.cluster.load(owner, file_id)
            if content is None:
                status = "MISSING"
            elif self.cluster.is_consistent(states):
                status = "CONSISTENT"
            else:
                self._heal(username, owner, file_id)
                content, states = self.cluster.load(owner, file_id)
                status = "RECOVERED" if self.cluster.is_consistent(states) else "DEGRADED"
            results.append({"file_id": file_id, "status": status, "replicas": dict(states)})
        oplog.log(username, "INTEGRITY_CHECK", None, None, "%d files checked" % len(results))
        return results

    # ----- system operations --------------------------------------------
    def system_status(self):
        active = self.sessions.active_sessions()
        servers = []
        for server in self.cluster.servers:
            servers.append({
                "server_id": server.server_id,
                "health": server.health_status(),
                "file_count": len(server.list_files()),
            })
        distribution = {
            file_id: list(servers_of_file)
            for file_id, (_owner, servers_of_file) in self.cluster.file_locations().items()
        }
        return {
            "active_sessions": len(active),
            "max_clients": self.sessions.max_clients,
            "active_users": sorted(set(s.get("username", "") for s in active)),
            "servers": servers,
            "distribution": distribution,
        }

    def get_config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_layout()
        ensure_config_files()
        oplog.log("system", "INIT_SYSTEM", None, None, "SUCCESS")

    def cleanup(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_layout()
        oplog.log("system", "CLEANUP_SYSTEM", None, None, "SUCCESS")
