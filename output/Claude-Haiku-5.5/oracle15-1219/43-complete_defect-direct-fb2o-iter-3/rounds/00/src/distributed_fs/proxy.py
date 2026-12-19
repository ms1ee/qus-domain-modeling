"""Proxy server: authentication, permission checks, locking, replication and recovery."""

import os
import shutil
import time

from distributed_fs import config, fsutil, logger, opqueue, paths
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.permissions import DEFAULT_LEVEL, PERMISSION_LEVELS, is_allowed
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageCluster

INDEX_RESOURCE = "index"
PERMISSION_RESOURCE = "permissions"
BUSY_MESSAGE = "File is being written by another process, please retry later."


class Proxy:
    def __init__(self):
        paths.ensure_base_dirs()
        self.system_config = config.load_system_config()
        self.users = config.load_users()
        self.storage = StorageCluster(paths.SERVER_NAMES)
        self.sessions = SessionStore(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.replica_count = int(self.system_config.get("replica_count", 2))

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _identifier(owner, file_name):
        return f"{owner}_{file_name}"

    @staticmethod
    def _validate_name(file_name):
        if (not file_name or file_name in (".", "..") or "/" in file_name
                or "\\" in file_name):
            raise FSError("Invalid file name.")

    def _require_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Please login first.")
        return session["username"]

    def _resolve(self, user, file_name):
        """Find a file: the user's own file first, else another user's file."""
        index = fsutil.read_json(paths.INDEX_FILE, {})
        own = self._identifier(user, file_name)
        if own in index:
            return own, index[own]
        candidates = sorted(k for k, v in index.items() if v.get("name") == file_name)
        if candidates:
            return candidates[0], index[candidates[0]]
        raise FSError("File not found.")

    @staticmethod
    def _load_permissions():
        return fsutil.read_json(paths.PERMISSIONS_CONFIG_FILE, {})

    def _check_access(self, user, identifier, entry, operation):
        level = self._load_permissions().get(identifier, DEFAULT_LEVEL)
        allowed = is_allowed(user, entry["owner"], level, operation)
        logger.log_operation(user, "PERMISSION_CHECK", identifier,
                             "GRANTED" if allowed else "DENIED",
                             f"operation={operation}; permission={level}")
        if not allowed:
            raise FSError("Permission denied.")

    def _guarded(self, user, operation, target, action):
        """Run action with an operation-queue record and operation logging."""
        queue_path = opqueue.enqueue(os.getpid(), user, operation, target)
        try:
            result = action()
        except FSError as exc:
            opqueue.complete(queue_path, "FAILED")
            logger.log_operation(user, operation, target, "FAILURE", exc.message)
            raise
        opqueue.complete(queue_path, "SUCCESS")
        logger.log_operation(user, operation, target, "SUCCESS")
        return result

    def _with_write_lock(self, identifier, action):
        lock = FileLock(f"file_{identifier}", stale_after=self.operation_timeout)
        if not lock.try_acquire():
            raise FSError(BUSY_MESSAGE)
        try:
            return action()
        finally:
            lock.release()

    def _replicate(self, owner, identifier, data):
        """Write data to up to replica_count available servers; return their names."""
        targets = self.storage.available_servers()
        if not targets:
            raise FSError("No storage server is available.")
        written = []
        for server in targets[:self.replica_count]:
            try:
                self.storage.write_replica(server, owner, identifier, data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("Failed to write file to any storage server.")
        return written

    def _read_with_recovery(self, identifier, owner):
        """Read from the first healthy replica and repair damaged replicas."""
        good = None
        damaged = []
        for server in paths.SERVER_NAMES:
            if not self.storage.is_available(server):
                continue
            data = self.storage.read_replica(server, owner, identifier)
            if data is None:
                damaged.append(server)
            elif good is None:
                good = data
        if good is None:
            raise FSError("File content is unavailable on all storage servers.")
        for server in damaged:
            try:
                self.storage.write_replica(server, owner, identifier, good)
                logger.log_operation("system", "REPLICA_RECOVERED", identifier,
                                     "SUCCESS", f"server={server}")
            except OSError:
                continue
        return good

    # ------------------------------------------------------------ authentication

    def login(self, username, password):
        user = self.users.get(username)
        if user is None:
            logger.log_operation(username, "LOGIN_FAILED", None, "FAILURE",
                                 "unknown user")
            raise FSError("User does not exist.")
        if user.get("password") != password:
            logger.log_operation(username, "LOGIN_FAILED", None, "FAILURE",
                                 "incorrect password")
            raise FSError("Incorrect password.")
        session_id = self.sessions.login(username, os.getpid())
        logger.log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS",
                             f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username = self._require_session(session_id)
        self.sessions.logout(session_id)
        logger.log_operation(username, "LOGOUT", None, "SUCCESS")
        return "Logged out."

    # ------------------------------------------------------------- file ops

    def create_file(self, session_id, file_name, permission):
        user = self._require_session(session_id)
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        identifier = self._identifier(user, file_name)

        def action():
            return self._with_write_lock(
                identifier,
                lambda: self._do_create(user, file_name, identifier, permission))

        self._guarded(user, "CREATE_FILE", identifier, action)
        return "File created successfully."

    def _do_create(self, user, file_name, identifier, permission):
        now = time.time()

        def mutate(index):
            if identifier in index:
                raise FSError("File already exists.")
            replicas = self._replicate(user, identifier, b"")
            index[identifier] = {
                "owner": user,
                "name": file_name,
                "size": 0,
                "sha256": fsutil.sha256_hex(b""),
                "created": now,
                "modified": now,
                "replicas": replicas,
            }

        fsutil.update_json(INDEX_RESOURCE, paths.INDEX_FILE, {}, mutate)
        fsutil.update_json(PERMISSION_RESOURCE, paths.PERMISSIONS_CONFIG_FILE, {},
                           lambda perms: perms.__setitem__(identifier, permission))

    def read_file(self, session_id, file_name):
        user = self._require_session(session_id)
        identifier, entry = self._resolve(user, file_name)

        def action():
            self._check_access(user, identifier, entry, "read")
            data = self._read_with_recovery(identifier, entry["owner"])
            return data.decode("utf-8", errors="replace")

        return self._guarded(user, "READ_FILE", identifier, action)

    def write_file(self, session_id, file_name, content):
        user = self._require_session(session_id)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        identifier, entry = self._resolve(user, file_name)

        def action():
            self._check_access(user, identifier, entry, "write")
            self._with_write_lock(identifier, lambda: self._do_write(identifier, data))
            return "File written successfully."

        return self._guarded(user, "WRITE_FILE", identifier, action)

    def _do_write(self, identifier, data):
        def mutate(index):
            entry = index.get(identifier)
            if entry is None:
                raise FSError("File not found.")
            replicas = self._replicate(entry["owner"], identifier, data)
            entry.update(size=len(data), sha256=fsutil.sha256_hex(data),
                         modified=time.time(), replicas=replicas)

        fsutil.update_json(INDEX_RESOURCE, paths.INDEX_FILE, {}, mutate)

    def delete_file(self, session_id, file_name):
        user = self._require_session(session_id)
        identifier, entry = self._resolve(user, file_name)

        def action():
            self._check_access(user, identifier, entry, "delete")
            self._with_write_lock(identifier, lambda: self._do_delete(identifier))
            return "File deleted successfully."

        return self._guarded(user, "DELETE_FILE", identifier, action)

    def _do_delete(self, identifier):
        def mutate(index):
            entry = index.pop(identifier, None)
            if entry is None:
                raise FSError("File not found.")
            for server in paths.SERVER_NAMES:
                self.storage.delete_replica(server, entry["owner"], identifier)

        fsutil.update_json(INDEX_RESOURCE, paths.INDEX_FILE, {}, mutate)
        fsutil.update_json(PERMISSION_RESOURCE, paths.PERMISSIONS_CONFIG_FILE, {},
                           lambda perms: perms.pop(identifier, None))

    # ----------------------------------------------------------- queries

    def search(self, session_id, keyword):
        """Search all storage servers for readable files whose name contains keyword."""
        user = self._require_session(session_id)
        needle = keyword.lower()
        index = fsutil.read_json(paths.INDEX_FILE, {})
        perms = self._load_permissions()
        found = {}
        for server in paths.SERVER_NAMES:
            for owner, identifier in self.storage.list_files(server):
                entry = index.get(identifier)
                if entry is None:
                    continue
                name = entry.get("name", identifier)
                if needle not in name.lower():
                    continue
                level = perms.get(identifier, DEFAULT_LEVEL)
                if not is_allowed(user, owner, level, "read"):
                    continue
                record = found.setdefault(identifier, {
                    "identifier": identifier,
                    "owner": owner,
                    "name": name,
                    "locations": [],
                })
                record["locations"].append(server)
        logger.log_operation(user, "SEARCH_FILE", keyword, "SUCCESS",
                             f"matches={len(found)}")
        return sorted(found.values(), key=lambda r: r["identifier"])

    def list_files(self, session_id):
        """List the current user's files with their replica distribution."""
        user = self._require_session(session_id)
        index = fsutil.read_json(paths.INDEX_FILE, {})
        perms = self._load_permissions()
        rows = []
        for identifier, entry in sorted(index.items()):
            if entry.get("owner") != user:
                continue
            locations = [s for s in paths.SERVER_NAMES
                         if self.storage.replica_exists(s, user, identifier)]
            rows.append({
                "name": entry.get("name", identifier),
                "identifier": identifier,
                "size": entry.get("size", 0),
                "permission": perms.get(identifier, DEFAULT_LEVEL),
                "locations": locations,
                "status": "healthy" if len(locations) >= self.replica_count else "degraded",
            })
        logger.log_operation(user, "LIST_FILES", None, "SUCCESS", f"count={len(rows)}")
        return rows

    def integrity(self, session_id=None):
        """Check every file's replicas against the recorded hash and repair them."""
        index = fsutil.read_json(paths.INDEX_FILE, {})
        rows = []
        for identifier, entry in sorted(index.items()):
            owner = entry["owner"]
            expected = entry.get("sha256")
            states = {}
            good = None
            for server in paths.SERVER_NAMES:
                if not self.storage.is_available(server):
                    states[server] = "unavailable"
                    continue
                data = self.storage.read_replica(server, owner, identifier)
                if data is None:
                    states[server] = "missing"
                elif expected is not None and fsutil.sha256_hex(data) != expected:
                    states[server] = "corrupted"
                else:
                    states[server] = "ok"
                    if good is None:
                        good = data
            if good is None:
                status = "LOST"
            else:
                repaired = False
                for server, state in list(states.items()):
                    if state in ("missing", "corrupted"):
                        try:
                            self.storage.write_replica(server, owner, identifier, good)
                            states[server] = "repaired"
                            repaired = True
                        except OSError:
                            pass
                if "unavailable" in states.values():
                    status = "DEGRADED"
                elif repaired:
                    status = "REPAIRED"
                else:
                    status = "OK"
            rows.append({
                "identifier": identifier,
                "owner": owner,
                "name": entry.get("name", identifier),
                "states": states,
                "status": status,
            })
        logger.log_operation("system", "INTEGRITY_CHECK", None, "SUCCESS",
                             f"files={len(rows)}")
        return rows

    def status(self):
        distribution = {}
        for server in paths.SERVER_NAMES:
            distribution[server] = [name for _, name in self.storage.list_files(server)]
        index = fsutil.read_json(paths.INDEX_FILE, {})
        return {
            "active_clients": [
                {"session_id": s["session_id"], "username": s["username"],
                 "client_id": s["client_id"]}
                for s in self.sessions.list_online()
            ],
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.server_status(),
            "distribution": distribution,
            "file_count": len(index),
        }

    def get_config(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_capacity": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.operation_timeout),
        }

    # ----------------------------------------------------------- management

    def init_system(self):
        paths.ensure_base_dirs()
        config.load_system_config()
        config.load_users()
        if not os.path.exists(paths.PERMISSIONS_CONFIG_FILE):
            fsutil.write_json(paths.PERMISSIONS_CONFIG_FILE, {})
        return "System initialized."

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/) but keep config/."""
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
        paths.ensure_base_dirs()
        return "System cleaned up."
