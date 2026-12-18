"""Proxy server: coordinates sessions, permissions, locking, queues, caching
metadata and storage servers. Every client process talks to one Proxy instance."""
import json
import os
import re
import shutil
from contextlib import contextmanager

from distributed_fs import config_store, fsutil, oplog, paths
from distributed_fs.access import check_access
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.opqueue import OperationQueue
from distributed_fs.protocol import Response
from distributed_fs.session import SessionStore
from distributed_fs.storage import StorageCluster

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
VERSIONS_RESOURCE = "file_versions"


class Proxy:
    """Central coordinator used by all clients."""

    def __init__(self):
        paths.ensure_directories()
        config_store.ensure_default_config()
        self.system_config = config_store.load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionStore(int(self.system_config["max_clients"]), self.timeout)
        self.queue = OperationQueue()
        self.last_read_info = None

    # ----- helpers ----------------------------------------------------------

    def _identity(self, session_id):
        if not session_id:
            raise DFSError("Please login first.", 401)
        record = self.sessions.get(session_id)
        if record is None:
            raise DFSError("Session is not valid. Please login again.", 401)
        return record["username"], record["client_id"]

    def _validate_name(self, file_name):
        if not file_name or not NAME_PATTERN.match(file_name):
            raise DFSError("Invalid file name.", 400)

    def _locate(self, username, file_name):
        found = self.storage.find_owner(file_name, username)
        if found is not None:
            return found
        return username, f"{username}_{file_name}"

    def _locate_existing(self, username, file_name):
        found = self.storage.find_owner(file_name, username)
        if found is None:
            raise DFSError("File not found.", 404)
        return found

    def _version(self, file_id):
        data = fsutil.read_json(paths.VERSIONS_FILE, {})
        if not isinstance(data, dict):
            return 0
        return int(data.get(file_id, 0))

    def _bump_version(self, file_id):
        lock = FileLock(VERSIONS_RESOURCE, os.getpid(), timeout=self.timeout)
        if not lock.acquire(wait=5.0):
            raise DFSError("System is busy, please retry later.", 423)
        try:
            data = fsutil.read_json(paths.VERSIONS_FILE, {})
            if not isinstance(data, dict):
                data = {}
            new_version = int(data.get(file_id, 0)) + 1
            data[file_id] = new_version
            fsutil.write_json_atomic(paths.VERSIONS_FILE, data)
            return new_version
        finally:
            lock.release()

    @contextmanager
    def _file_lock(self, file_id, owner):
        """Exclusive write lock; fails immediately when another process holds it."""
        lock = FileLock(f"file_{file_id}", owner, timeout=self.timeout)
        if not lock.acquire(wait=0.0):
            raise DFSError(
                "File is being written by another process, please retry later.", 423
            )
        try:
            yield
        finally:
            lock.release()

    def _run(self, username, client_id, operation, target, params, action):
        """Execute an operation through the operation queue and log its outcome."""
        _request, path = self.queue.enqueue(client_id, operation, target, params)
        try:
            result = action()
        except Exception as exc:
            status = getattr(exc, "status_code", 500)
            message = getattr(exc, "message", str(exc))
            self.queue.complete(path, Response(status, message))
            oplog.log_operation(username, operation, target, "FAILED", message)
            raise
        self.queue.complete(path, Response(200, "OK"))
        detail = json.dumps(params, sort_keys=True) if params else "-"
        oplog.log_operation(username, operation, target, "SUCCESS", detail)
        return result

    # ----- session management -----------------------------------------------

    def login(self, username, password):
        """Authenticate a user and open a session. Returns the session id."""
        users = config_store.load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            oplog.log_operation(username or "-", "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise DFSError("Invalid username or password.", 401)
        session_id, client_id = self.sessions.create(username)
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        username, client_id = self._identity(session_id)
        self.sessions.remove(session_id)
        oplog.log_operation(username, "LOGOUT", "-", "SUCCESS", f"client={client_id}")

    # ----- file operations --------------------------------------------------

    def create_file(self, session_id, file_name, permission="private"):
        username, client_id = self._identity(session_id)
        self._validate_name(file_name)
        if permission not in config_store.VALID_PERMISSIONS:
            raise DFSError("Invalid permission. Use full, writable, readonly or private.", 400)
        file_id = f"{username}_{file_name}"

        def action():
            with self._file_lock(file_id, client_id):
                if self.storage.replicas_present(username, file_id):
                    raise DFSError("File already exists.", 409)
                self.storage.write_replicas(username, file_id, "")
                config_store.set_permission(file_id, permission)
                version = self._bump_version(file_id)
            return {"owner": username, "file_id": file_id, "version": version}

        return self._run(username, client_id, "CREATE_FILE", file_id,
                         {"permission": permission}, action)

    def read_file(self, session_id, file_name):
        """Return the content of a file. Also sets last_read_info for client caching."""
        username, client_id = self._identity(session_id)
        self._validate_name(file_name)
        owner, file_id = self._locate_existing(username, file_name)

        def action():
            check_access(username, owner, file_id, "read")
            version = self._version(file_id)
            content = self.storage.read_content(owner, file_id)
            return content, version

        content, version = self._run(username, client_id, "READ_FILE", file_id, None, action)
        self.last_read_info = {"owner": owner, "file_id": file_id, "version": version}
        return content

    def write_file(self, session_id, file_name, content):
        """Write text content to a file, creating it (private) when absent."""
        username, client_id = self._identity(session_id)
        self._validate_name(file_name)
        if not isinstance(content, str):
            raise DFSError("Content must be text.", 400)
        size = len(content.encode("utf-8"))
        if size > int(self.system_config.get("max_file_size", 500 * 1024)):
            raise DFSError("File exceeds the 500KB size limit.", 413)
        owner, file_id = self._locate(username, file_name)

        def action():
            check_access(username, owner, file_id, "write")
            with self._file_lock(file_id, client_id):
                created = not self.storage.replicas_present(owner, file_id)
                if created:
                    config_store.set_permission(file_id, "private")
                self.storage.write_replicas(owner, file_id, content)
                version = self._bump_version(file_id)
            return {"owner": owner, "file_id": file_id, "version": version, "created": created}

        return self._run(username, client_id, "WRITE_FILE", file_id, {"size": size}, action)

    def delete_file(self, session_id, file_name):
        username, client_id = self._identity(session_id)
        self._validate_name(file_name)
        owner, file_id = self._locate_existing(username, file_name)

        def action():
            check_access(username, owner, file_id, "delete")
            with self._file_lock(file_id, client_id):
                self.storage.delete_replicas(owner, file_id)
                config_store.set_permission(file_id, None)
                self._bump_version(file_id)
            return {"file_id": file_id}

        return self._run(username, client_id, "DELETE_FILE", file_id, None, action)

    def validate_cached(self, session_id, owner, file_id, version):
        """Check a cached copy: permission is verified and the copy must be current."""
        username, _client_id = self._identity(session_id)
        check_access(username, owner, file_id, "read")
        if version is None or self._version(file_id) != version:
            return False
        if not self.storage.replicas_present(owner, file_id):
            return False
        oplog.log_operation(username, "CACHE_HIT", file_id, "SUCCESS", "served from local cache")
        return True

    # ----- queries ----------------------------------------------------------

    def search_files(self, session_id, keyword):
        self._identity(session_id)
        needle = keyword.lower()
        permissions = config_store.load_permissions()
        results = []
        for file_id, info in sorted(self.storage.all_files().items()):
            if needle in info["name"].lower():
                results.append({
                    "file_id": file_id,
                    "name": info["name"],
                    "owner": info["owner"],
                    "servers": sorted(info["servers"]),
                    "permission": permissions.get(file_id, "private"),
                })
        return results

    def list_files(self, session_id, owner=None):
        username, _client_id = self._identity(session_id)
        owner = owner or username
        permissions = config_store.load_permissions()
        result = []
        for file_id, info in sorted(self.storage.all_files().items()):
            if info["owner"] != owner:
                continue
            result.append({
                "name": info["name"],
                "owner": owner,
                "file_id": file_id,
                "permission": permissions.get(file_id, "private"),
                "size_bytes": info["size"],
                "replicas": self.storage.replica_status(owner, file_id),
            })
        return result

    def integrity_check(self, session_id):
        self._identity(session_id)
        report = []
        for file_id, info in sorted(self.storage.all_files().items()):
            report.append(self.storage.integrity(info["owner"], file_id))
        return report

    def get_status(self, session_id=None):
        active = [
            {
                "client_id": record["client_id"],
                "username": record["username"],
                "pid": record["pid"],
                "login_status": record.get("login_status", "online"),
                "login_time": record.get("login_time", "-"),
            }
            for record in self.sessions.active()
        ]
        health = self.storage.health_status()
        servers = {
            name: {"status": health[name], "path": paths.server_root(name)}
            for name in self.storage.servers
        }
        return {
            "active_clients": active,
            "max_clients": int(self.system_config["max_clients"]),
            "storage_servers": servers,
            "file_distribution": self.storage.distribution(),
        }

    def get_config(self):
        return dict(self.system_config)

    # ----- system management ------------------------------------------------

    def init_system(self):
        paths.ensure_directories()
        config_store.ensure_default_config()

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) and keep config/ intact."""
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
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
        paths.ensure_directories()
