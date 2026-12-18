"""Proxy server: the middle tier between client processes and storage servers."""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs import config, paths
from distributed_fs.errors import DFSError
from distributed_fs.fileutil import checksum, read_json, validate_file_name
from distributed_fs.locking import FileLock, locked_update_json
from distributed_fs.logger import log_operation
from distributed_fs.op_queue import OperationQueue
from distributed_fs.permissions import is_allowed
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager

METADATA_RESOURCE = "metadata"
PERMISSIONS_RESOURCE = "permissions"
BUSY_MESSAGE = "File is being written by another process, please retry later."
PERMISSION_DENIED = "Permission denied."


def _iso(ts):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for entry in os.listdir(directory):
        path = os.path.join(directory, entry)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        except OSError:
            pass


class Proxy:
    def __init__(self):
        paths.ensure_layout()
        config.ensure_config()
        settings = config.load_system()
        servers = list(settings["storage_servers"])
        self.system_config = {
            "cache_size": int(settings["cache_size"]),
            "max_clients": int(settings["max_clients"]),
            "operation_timeout": int(settings["operation_timeout"]),
            "max_file_size": int(settings["max_file_size"]),
            "storage_servers": servers,
            "storage_server_count": len(servers),
        }
        self.timeout = self.system_config["operation_timeout"]
        self.replica_servers = servers[:max(1, int(settings["replica_count"]))]
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self.storage = StorageManager(servers)
        self.queue = OperationQueue()

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        users = config.load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", target=client_id, result="FAILED")
            raise DFSError("Invalid username or password.")
        session_id = self.sessions.create(username, client_id)
        log_operation(record.get("user_id", username), "LOGIN_SUCCESS",
                      target=client_id, result="SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", target=session["client_id"],
                      result="SUCCESS")

    # ------------------------------------------------------------------
    # Metadata helpers
    # ------------------------------------------------------------------
    def _index(self):
        doc = read_json(paths.METADATA_FILE, {"files": {}})
        files = doc.get("files", {}) if isinstance(doc, dict) else {}
        return files if isinstance(files, dict) else {}

    def _update_index(self, mutate):
        return locked_update_json(
            paths.METADATA_FILE, {"files": {}},
            lambda data: mutate(data.setdefault("files", {})),
            METADATA_RESOURCE, self.timeout)

    def _level(self, file_id):
        perms = config.load_permissions()
        return perms.get(file_id, "private")

    def _set_permission(self, file_id, level):
        locked_update_json(paths.PERMISSIONS_FILE, {},
                           lambda perms: perms.__setitem__(file_id, level),
                           PERMISSIONS_RESOURCE, self.timeout)

    def _remove_permission(self, file_id):
        locked_update_json(paths.PERMISSIONS_FILE, {},
                           lambda perms: perms.pop(file_id, None),
                           PERMISSIONS_RESOURCE, self.timeout)

    def _resolve(self, username, file_name):
        """Own file first, otherwise the first other user's file with this name."""
        files = self._index()
        own_id = "{}_{}".format(username, file_name)
        if own_id in files:
            return own_id, files[own_id]
        for file_id in sorted(files):
            meta = files[file_id]
            if meta.get("file_name") == file_name:
                return file_id, meta
        raise DFSError("File not found.")

    def _check_permission(self, username, file_id, owner, operation):
        level = self._level(file_id)
        allowed = is_allowed(username, owner, level, operation)
        log_operation(username, "PERMISSION_CHECK", target=file_id,
                      result="GRANTED" if allowed else "DENIED",
                      permission=level, detail="requested=" + operation)
        if not allowed:
            raise DFSError(PERMISSION_DENIED)
        return level

    @contextmanager
    def _file_lock(self, file_id):
        lock = FileLock("file_" + file_id, self.timeout)
        if not lock.acquire(0.0):
            raise DFSError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _describe(self, file_id, meta, level):
        owner = meta.get("owner")
        replicas = list(meta.get("replicas", []))
        servers = [s for s in replicas if self.storage.replica_exists(s, owner, file_id)]
        return {
            "file_id": file_id,
            "file_name": meta.get("file_name"),
            "owner": owner,
            "permission": level,
            "size": meta.get("size", 0),
            "servers": servers,
            "replicas": replicas,
        }

    # ------------------------------------------------------------------
    # Replica handling
    # ------------------------------------------------------------------
    def _write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every replica server."""
        written = 0
        for server in self.replica_servers:
            self.storage.try_restore(server)
            if self.storage.write_replica(server, owner, file_id, content):
                written += 1
        return written > 0

    def _write_good_copies(self, file_id, owner, content, servers):
        repaired = []
        for server in servers:
            if self.storage.write_replica(server, owner, file_id, content):
                repaired.append(server)
                log_operation("system", "RECOVER_REPLICA", target=file_id,
                              result="SUCCESS", detail="server=" + server)
        return repaired

    def _read_verified(self, file_id, meta):
        owner = meta.get("owner")
        expected = meta.get("checksum")
        servers = list(meta.get("replicas") or self.replica_servers)
        good = None
        bad = []
        for server in servers:
            self.storage.try_restore(server)
            content = self.storage.read_replica(server, owner, file_id)
            if content is not None and checksum(content) == expected:
                if good is None:
                    good = content
            else:
                bad.append(server)
        if good is None:
            raise DFSError("File data is unavailable on all storage servers.")
        if bad:
            # Automatic recovery from another valid copy; skipped if the file is busy.
            lock = FileLock("file_" + file_id, self.timeout)
            if lock.acquire(0.0):
                try:
                    self._write_good_copies(file_id, owner, good, bad)
                finally:
                    lock.release()
        return good

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def _run(self, session, operation, target, action, queued):
        ticket = None
        if queued:
            ticket = self.queue.enqueue(session["client_id"], session["username"],
                                        operation, target)
        try:
            result = action()
        except DFSError as exc:
            if ticket:
                self.queue.finish(ticket, "failed", str(exc))
            log_operation(session["username"], operation, target, result="FAILED",
                          detail=str(exc))
            raise
        if ticket:
            self.queue.finish(ticket, "completed")
        log_operation(session["username"], operation, target, result="SUCCESS")
        return result

    def create_file(self, session_id, file_name, permission):
        session = self.sessions.get(session_id)
        return self._run(session, "CREATE_FILE", file_name,
                         lambda: self._create(session["username"], file_name, permission),
                         queued=True)

    def _create(self, username, file_name, permission):
        validate_file_name(file_name)
        if permission not in config.PERMISSION_LEVELS:
            raise DFSError("Invalid permission level. Use full, writable, readonly or private.")
        file_id = "{}_{}".format(username, file_name)
        with self._file_lock(file_id):
            if file_id in self._index():
                raise DFSError("File already exists.")
            if not self._write_replicas(username, file_id, ""):
                raise DFSError("No storage server is available.")
            now = time.time()
            meta = {
                "file_id": file_id,
                "file_name": file_name,
                "owner": username,
                "size": 0,
                "checksum": checksum(""),
                "created_at": _iso(now),
                "modified_at": _iso(now),
                "replicas": list(self.replica_servers),
            }
            self._update_index(lambda files: files.__setitem__(file_id, meta))
            self._set_permission(file_id, permission)
        return file_id

    def read_file(self, session_id, file_name):
        session = self.sessions.get(session_id)
        return self._run(session, "READ_FILE", file_name,
                         lambda: self._read(session["username"], file_name),
                         queued=False)

    def _read(self, username, file_name):
        validate_file_name(file_name)
        file_id, meta = self._resolve(username, file_name)
        self._check_permission(username, file_id, meta.get("owner"), "read")
        return self._read_verified(file_id, meta)

    def write_file(self, session_id, file_name, content):
        session = self.sessions.get(session_id)
        return self._run(session, "WRITE_FILE", file_name,
                         lambda: self._write(session["username"], file_name, content),
                         queued=True)

    def _write(self, username, file_name, content):
        validate_file_name(file_name)
        if not isinstance(content, str):
            raise DFSError("Content must be text.")
        data = content.encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise DFSError("File exceeds the 500KB size limit.")
        file_id, meta = self._resolve(username, file_name)
        self._check_permission(username, file_id, meta.get("owner"), "write")
        with self._file_lock(file_id):
            if not self._write_replicas(meta.get("owner"), file_id, content):
                raise DFSError("No storage server is available.")
            digest = checksum(content)
            now = time.time()

            def update(files):
                entry = files.get(file_id)
                if entry is None:
                    raise DFSError("File not found.")
                entry.update(size=len(data), checksum=digest, modified_at=_iso(now))

            self._update_index(update)
        return len(data)

    def delete_file(self, session_id, file_name):
        session = self.sessions.get(session_id)
        return self._run(session, "DELETE_FILE", file_name,
                         lambda: self._delete(session["username"], file_name),
                         queued=True)

    def _delete(self, username, file_name):
        validate_file_name(file_name)
        file_id, meta = self._resolve(username, file_name)
        owner = meta.get("owner")
        self._check_permission(username, file_id, owner, "delete")
        with self._file_lock(file_id):
            for server in meta.get("replicas", []):
                self.storage.remove_replica(server, owner, file_id)
            self._update_index(lambda files: files.pop(file_id, None))
            self._remove_permission(file_id)
        return file_id

    def search_files(self, session_id, keyword):
        """Search file names across all storage servers visible to the user."""
        session = self.sessions.get(session_id)
        username = session["username"]
        needle = str(keyword).lower()
        results = []
        for file_id, meta in sorted(self._index().items()):
            if needle not in str(meta.get("file_name", "")).lower():
                continue
            level = self._level(file_id)
            if not is_allowed(username, meta.get("owner"), level, "read"):
                continue
            results.append(self._describe(file_id, meta, level))
        return results

    def list_files(self, session_id, owner=None):
        session = self.sessions.get(session_id)
        username = session["username"]
        target = owner or username
        if target not in config.load_users():
            raise DFSError("Unknown user: {}.".format(target))
        results = []
        for file_id, meta in sorted(self._index().items()):
            if meta.get("owner") != target:
                continue
            level = self._level(file_id)
            if not is_allowed(username, target, level, "read"):
                continue
            results.append(self._describe(file_id, meta, level))
        return results

    # ------------------------------------------------------------------
    # Integrity, status and system management
    # ------------------------------------------------------------------
    def integrity_check(self, session_id):
        session = self.sessions.get(session_id)
        report = []
        for file_id, meta in sorted(self._index().items()):
            report.append(self._verify_file(file_id, meta))
        log_operation(session["username"], "INTEGRITY_CHECK", result="SUCCESS",
                      detail="files={}".format(len(report)))
        return report

    def _verify_file(self, file_id, meta):
        try:
            with self._file_lock(file_id):
                return self._verify_and_repair(file_id, meta)
        except DFSError:
            return {"file_id": file_id, "status": "skipped",
                    "replicas": {}, "detail": "file is being written"}

    def _verify_and_repair(self, file_id, meta):
        owner = meta.get("owner")
        expected = meta.get("checksum")
        replicas = list(meta.get("replicas") or self.replica_servers)
        states = {}
        contents = {}
        for server in replicas:
            self.storage.try_restore(server)
            if not self.storage.is_available(server):
                states[server] = "unavailable"
                continue
            content = self.storage.read_replica(server, owner, file_id)
            if content is None:
                states[server] = "missing"
            elif checksum(content) != expected:
                states[server] = "corrupted"
            else:
                states[server] = "ok"
                contents[server] = content
        healthy = [s for s in replicas if states[s] == "ok"]
        if not healthy:
            status = "lost"
        else:
            good = contents[healthy[0]]
            repair_targets = [s for s in replicas if states[s] in ("missing", "corrupted")]
            repaired = self._write_good_copies(file_id, owner, good, repair_targets)
            for server in repaired:
                states[server] = "repaired"
            if all(states[s] in ("ok", "repaired") for s in replicas):
                status = "repaired" if repaired else "consistent"
            else:
                status = "degraded"
        return {"file_id": file_id, "file_name": meta.get("file_name"),
                "owner": owner, "status": status, "replicas": states}

    def status(self):
        active = [{"client_id": s.get("client_id"),
                   "username": s.get("username"),
                   "login_status": s.get("login_status"),
                   "pid": s.get("pid")}
                  for s in self.sessions.active()]
        files = {}
        for file_id, meta in sorted(self._index().items()):
            owner = meta.get("owner")
            servers = [s for s in meta.get("replicas", [])
                       if self.storage.replica_exists(s, owner, file_id)]
            files[file_id] = {"owner": owner, "servers": servers}
        return {
            "active_clients": active,
            "max_clients": self.system_config["max_clients"],
            "servers": self.storage.health_report(),
            "files": files,
        }

    def config_summary(self):
        return {
            "storage_server_count": self.system_config["storage_server_count"],
            "max_clients": self.system_config["max_clients"],
            "cache_capacity_limit": self.system_config["cache_size"],
            "operation_timeout_seconds": self.system_config["operation_timeout"],
        }

    def init_system(self):
        paths.ensure_layout()
        config.ensure_config()

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/) but keep config/."""
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(directory)
        paths.ensure_layout()
        log_operation("system", "CLEANUP", result="SUCCESS")
