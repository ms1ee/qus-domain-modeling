"""Proxy server: sessions, permission checks, replicated storage and logging."""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.locking import LockBusyError, exclusive
from distributed_fs.logger import OperationLogger
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.paths import (CLIENTS_DIR, INDEX_FILE, LOGS_DIR, SERVERS_DIR,
                                  ensure_layout)
from distributed_fs.permissions import (OPERATIONS, PERMISSION_LEVELS, PRIVATE,
                                        is_allowed, load_levels, save_levels)
from distributed_fs.session import SessionManager
from distributed_fs.settings import load_system_config, load_users
from distributed_fs.storage import ReplicaManager, sha256_text

META_RESOURCE = "metadata"
META_BUSY = "Metadata is busy, please retry later."
WRITE_BUSY = "File is being written by another process. Please retry later."
READ_RETRIES = 10
READ_RETRY_DELAY = 0.05
INVALID_NAME_CHARS = set('/\\:*?"<>|')


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def validate_file_name(name):
    if (not name or name in (".", "..") or name != name.strip()
            or len(name) > 128 or any(ch in INVALID_NAME_CHARS for ch in name)):
        raise FSError("Invalid file name.")


class Proxy:
    """Central coordinator used by every client process."""

    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.users = load_users()
        self.storage_servers = list(self.system_config.get("storage_servers", ["server1", "server2"]))
        self.max_clients = int(self.system_config["max_clients"])
        self.cache_size = int(self.system_config["cache_size"])
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.logger = OperationLogger()
        self.queue = OperationQueue()
        self.sessions = SessionManager(self.max_clients, self.operation_timeout)
        self.replicas = ReplicaManager(self.storage_servers)

    # ------------------------------------------------------------------ helpers

    def _meta_lock(self):
        return exclusive(META_RESOURCE, self.operation_timeout, wait=5.0, busy_message=META_BUSY)

    def _file_lock(self, file_id):
        return exclusive("file_%s" % file_id, self.operation_timeout, wait=0.0,
                         busy_message=WRITE_BUSY)

    def _load_index(self):
        data = read_json(INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_index(self, index):
        write_json_atomic(INDEX_FILE, index)

    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        record = self.sessions.get(session_id)
        if record is None:
            raise FSError("Session is not valid. Please login again.")
        return record

    def _lookup(self, username, file_name):
        """Resolve a file name: the user's own file first, then any owner's file."""
        index = self._load_index()
        own_id = "%s_%s" % (username, file_name)
        if own_id in index:
            return own_id, index[own_id]
        for file_id in sorted(index):
            if index[file_id].get("name") == file_name:
                return file_id, index[file_id]
        raise FSError("File not found.")

    def _authorize(self, username, file_id, meta, operation, file_name):
        level = load_levels().get(file_id, PRIVATE)
        owner = meta.get("owner")
        allowed = is_allowed(operation, level, owner == username)
        self.logger.log(username, "PERMISSION_CHECK", file_name,
                        "GRANTED" if allowed else "DENIED",
                        "operation=%s permission=%s owner=%s" % (operation, level, owner))
        if not allowed:
            raise FSError("Permission denied.")
        return level

    def _finish(self, session, operation, target, queue_path, ok, message, detail=""):
        self.logger.log(session["username"], operation, target,
                        "SUCCESS" if ok else "FAILURE", detail or message)
        self.queue.complete(queue_path, 0 if ok else 1, message)

    @contextmanager
    def _operation(self, session, operation, target):
        queue_path = self.queue.submit(session["client_id"], operation, target)
        state = {"detail": ""}
        try:
            yield state
        except FSError as exc:
            self._finish(session, operation, target, queue_path, False, str(exc), state["detail"])
            raise
        except Exception as exc:
            self._finish(session, operation, target, queue_path, False,
                         "Internal error: %s" % exc, state["detail"])
            raise
        self._finish(session, operation, target, queue_path, True, "OK", state["detail"])

    def _read_current(self, owner, file_id):
        """Read a consistent copy, retrying briefly if a write is in progress."""
        meta = None
        for _ in range(READ_RETRIES):
            meta = self._load_index().get(file_id)
            if meta is None:
                raise FSError("File not found.")
            text = self.replicas.read_valid(owner, file_id, meta.get("sha256"))
            if text is not None:
                return text, meta
            time.sleep(READ_RETRY_DELAY)
        return None, meta

    # ------------------------------------------------------------ session api

    def login(self, username, password):
        user = self.users.get(username)
        if not isinstance(user, dict) or user.get("password") != password:
            self.logger.log(username or "-", "LOGIN_FAILURE", "-", "FAILURE",
                            "invalid username or password")
            raise FSError("Login failed: invalid username or password.")
        try:
            record = self.sessions.create(username, os.getpid())
        except FSError as exc:
            self.logger.log(username, "LOGIN_FAILURE", "-", "FAILURE", str(exc))
            raise
        self.logger.log(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                        "client=%s" % record["client_id"])
        return record

    def logout(self, session_id):
        record = self._session(session_id)
        self.sessions.remove(session_id)
        self.logger.log(record["username"], "LOGOUT", "-", "SUCCESS",
                        "client=%s" % record["client_id"])

    # -------------------------------------------------------------- file api

    def authorize(self, session_id, file_name, operation="read"):
        """Verify that the session may perform operation on file_name."""
        if operation not in OPERATIONS:
            raise FSError("Unknown operation: %s" % operation)
        session = self._session(session_id)
        file_id, meta = self._lookup(session["username"], file_name)
        self._authorize(session["username"], file_id, meta, operation, file_name)
        return file_id

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        with self._operation(session, "READ_FILE", file_name) as state:
            file_id, meta = self._lookup(session["username"], file_name)
            self._authorize(session["username"], file_id, meta, "read", file_name)
            text, current = self._read_current(meta["owner"], file_id)
            if text is None:
                raise FSError("No valid replica is available for this file.")
            repaired = self.replicas.repair(current["owner"], file_id, text)
            detail = "file_id=%s" % file_id
            if repaired:
                detail += " recovered=%s" % ",".join(repaired)
            state["detail"] = detail
            return text

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        with self._operation(session, "CREATE_FILE", file_name) as state:
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            username = session["username"]
            file_id = "%s_%s" % (username, file_name)
            with self._meta_lock():
                index = self._load_index()
                if file_id in index:
                    raise FSError("File already exists.")
                empty_sha = sha256_text("")
                self.replicas.write_all(username, file_id, "")
                now = _now()
                index[file_id] = {
                    "owner": username,
                    "name": file_name,
                    "size": 0,
                    "created": now,
                    "updated": now,
                    "sha256": empty_sha,
                }
                levels = load_levels()
                levels[file_id] = permission
                save_levels(levels)
                self._save_index(index)
            state["detail"] = "file_id=%s permission=%s" % (file_id, permission)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        with self._operation(session, "WRITE_FILE", file_name) as state:
            size = len(content.encode("utf-8"))
            if size > self.max_file_size:
                raise FSError("File exceeds the 500KB size limit.")
            file_id, meta = self._lookup(session["username"], file_name)
            self._authorize(session["username"], file_id, meta, "write", file_name)
            with self._file_lock(file_id):
                written, failed = self.replicas.write_all(meta["owner"], file_id, content)
                with self._meta_lock():
                    index = self._load_index()
                    entry = index.get(file_id)
                    if entry is None:
                        raise FSError("File not found.")
                    entry["size"] = size
                    entry["sha256"] = sha256_text(content)
                    entry["updated"] = _now()
                    self._save_index(index)
            detail = "file_id=%s written=%s" % (file_id, ",".join(written))
            if failed:
                detail += " failed=%s" % ",".join(failed)
            state["detail"] = detail

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        with self._operation(session, "DELETE_FILE", file_name) as state:
            file_id, meta = self._lookup(session["username"], file_name)
            self._authorize(session["username"], file_id, meta, "delete", file_name)
            with self._file_lock(file_id):
                with self._meta_lock():
                    index = self._load_index()
                    if index.pop(file_id, None) is None:
                        raise FSError("File not found.")
                    self.replicas.delete_all(meta["owner"], file_id)
                    levels = load_levels()
                    levels.pop(file_id, None)
                    save_levels(levels)
                    self._save_index(index)
            state["detail"] = "file_id=%s" % file_id

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        if not keyword:
            raise FSError("Search keyword must not be empty.")
        needle = keyword.lower()
        index = self._load_index()
        levels = load_levels()
        results = []
        for file_id in sorted(index):
            meta = index[file_id]
            name = meta.get("name", file_id)
            if needle not in name.lower():
                continue
            owner = meta.get("owner")
            locations = []
            for server in self.storage_servers:
                path = self.replicas.replica_path(server, owner, file_id)
                if os.path.isfile(path):
                    locations.append("%s/%s/%s" % (server, owner, file_id))
            results.append({
                "file_id": file_id,
                "name": name,
                "owner": owner,
                "permission": levels.get(file_id, PRIVATE),
                "locations": locations,
            })
        self.logger.log(session["username"], "SEARCH_FILES", keyword, "SUCCESS",
                        "matches=%d" % len(results))
        return results

    def list_files(self, owner):
        if owner not in self.users:
            raise FSError("Unknown user: %s" % owner)
        index = self._load_index()
        levels = load_levels()
        rows = []
        for file_id in sorted(index):
            meta = index[file_id]
            if meta.get("owner") != owner:
                continue
            rows.append({
                "file_id": file_id,
                "name": meta.get("name", file_id),
                "owner": owner,
                "permission": levels.get(file_id, PRIVATE),
                "size": meta.get("size", 0),
                "distribution": self.replicas.replica_states(owner, file_id, meta.get("sha256")),
            })
        return rows

    # -------------------------------------------------------- system api

    def integrity_check(self):
        reports = []
        index = self._load_index()
        for file_id in sorted(index):
            meta = index[file_id]
            owner = meta.get("owner")
            expected = meta.get("sha256")
            states = {}
            repaired = []
            try:
                with self._file_lock(file_id):
                    states = self.replicas.replica_states(owner, file_id, expected)
                    if all(value == "OK" for value in states.values()):
                        status = "consistent"
                    else:
                        text = self.replicas.read_valid(owner, file_id, expected)
                        if text is None:
                            status = "lost"
                        else:
                            repaired = self.replicas.repair(owner, file_id, text)
                            status = "recovered" if repaired else "inconsistent"
                            states = self.replicas.replica_states(owner, file_id, expected)
            except LockBusyError:
                status = "busy"
            reports.append({
                "file_id": file_id,
                "status": status,
                "replicas": states,
                "repaired": repaired,
            })
        self.logger.log("system", "INTEGRITY_CHECK", "-", "SUCCESS",
                        "files=%d" % len(reports))
        return reports

    def status(self):
        servers = {server: self.replicas.health(server) for server in self.storage_servers}
        index = self._load_index()
        distribution = {server: 0 for server in self.storage_servers}
        for file_id, meta in index.items():
            for server in self.storage_servers:
                path = self.replicas.replica_path(server, meta.get("owner"), file_id)
                if os.path.isfile(path):
                    distribution[server] += 1
        active = [{
            "client_id": rec.get("client_id"),
            "username": rec.get("username"),
            "pid": rec.get("pid"),
            "login_time": rec.get("login_time"),
        } for rec in self.sessions.active()]
        return {
            "active_clients": active,
            "storage_servers": servers,
            "file_count": len(index),
            "file_distribution": distribution,
        }

    def get_config(self):
        return {
            "storage_server_count": len(self.storage_servers),
            "max_clients": self.max_clients,
            "cache_capacity": self.cache_size,
            "operation_timeout": self.operation_timeout,
            "max_file_size_kb": self.max_file_size // 1024,
        }

    def init_system(self):
        ensure_layout()
        load_system_config()
        load_users()
        self.logger.log("system", "INIT", "-", "SUCCESS", "")

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                path = os.path.join(base, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_layout()
