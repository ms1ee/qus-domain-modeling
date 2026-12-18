"""Proxy server: coordinates sessions, permissions, locking, caching and storage."""

import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs import config
from distributed_fs.auth import authenticate
from distributed_fs.errors import (
    AuthError,
    BusyError,
    DFSError,
    FileNotFound,
    PermissionDenied,
    SessionError,
    StorageError,
)
from distributed_fs.file_index import FileIndex
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import write_json_atomic
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.permissions import (
    can_access,
    check_access,
    get_level,
    remove_level,
    set_level,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster, sha256_bytes

_INVALID_CHARS = set('\\/:*?"<>|')


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _healthy(states):
    return all(state == "ok" for state in states.values())


def validate_file_name(name):
    if not name or name in (".", "..") or len(name) > 128:
        raise DFSError("Invalid file name.")
    if any(ch in _INVALID_CHARS or ord(ch) < 32 for ch in name):
        raise DFSError("Invalid file name.")
    return name


def _new_meta(owner, name, size, sha, replicas):
    now = _now()
    return {
        "name": name,
        "owner": owner,
        "created": now,
        "updated": now,
        "size": size,
        "sha256": sha,
        "replicas": list(replicas),
    }


def _clear_directory(directory):
    os.makedirs(directory, exist_ok=True)
    for entry in os.listdir(directory):
        path = os.path.join(directory, entry)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            pass


@contextmanager
def _audited(operation, username, target, client_id):
    """Log a failed operation before the error propagates."""
    try:
        yield
    except DFSError as exc:
        log_operation(operation, user=username, target=target, result="FAILED",
                      detail=str(exc), client_id=client_id)
        raise


class Proxy:
    """Central proxy between clients and the storage servers."""

    def __init__(self):
        config.ensure_default_config()
        config.ensure_base_dirs()
        self.system_config = config.load_system_config()
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.op_timeout = float(self.system_config["operation_timeout"])
        self.lock_wait = float(self.system_config["lock_wait_timeout"])
        self.storage = StorageCluster(
            self.system_config["storage_servers"],
            self.system_config["replica_count"],
        )
        self.sessions = SessionManager(self.max_clients)
        self.index = FileIndex()
        self.queue = OperationQueue()

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------
    def _session(self, session_id):
        record = self.sessions.get(session_id)
        if record is None:
            raise SessionError("Not logged in. Use 'login <username> <password>' first.")
        return record

    def _meta(self, file_id):
        meta = self.index.get(file_id)
        if meta is None:
            raise FileNotFound()
        return meta

    def _resolve_checked(self, username, file_name, operation):
        file_id = self.index.resolve(username, file_name)
        if file_id is None:
            raise FileNotFound()
        meta = self.index.get(file_id) or {}
        if not check_access(username, meta.get("owner", ""), file_id, operation, file_name):
            raise PermissionDenied()
        return file_id

    @contextmanager
    def _file_op(self, file_id, client_id, operation, exclusive):
        """Queue the request, then hold the file lock for the operation."""
        request_id = self.queue.enqueue(file_id, client_id, operation)
        lock = FileLock(config.lock_path(file_id), exclusive=exclusive,
                        stale_after=self.op_timeout)
        status = "FAILED"
        try:
            if not lock.acquire(timeout=self.lock_wait):
                raise BusyError()
            yield
            status = "DONE"
        finally:
            lock.release()
            self.queue.complete(file_id, request_id, status)

    def _heal(self, owner, file_id, sha, client_id):
        """Automatically recover unavailable replicas from healthy copies."""
        states = self.storage.replica_states(owner, file_id, sha)
        if _healthy(states):
            return []
        repaired = []
        try:
            with self._file_op(file_id, client_id, "RECOVERY", True):
                repaired = self.storage.recover(owner, file_id, sha)
        except BusyError:
            return []
        except StorageError as exc:
            log_operation("RECOVERY", target=file_id, result="FAILED",
                          detail=str(exc), client_id=client_id)
            return []
        if repaired:
            log_operation("RECOVERY", target=file_id, result="SUCCESS",
                          detail="repaired=" + ",".join(repaired), client_id=client_id)
        return repaired

    # ------------------------------------------------------------------
    # session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        try:
            if not authenticate(username, password):
                raise AuthError()
            record = self.sessions.create(username, str(os.getpid()), os.getpid())
        except DFSError as exc:
            log_operation("LOGIN_FAILURE", user=username, result="FAILED", detail=str(exc))
            raise
        log_operation("LOGIN_SUCCESS", user=username, result="SUCCESS",
                      detail=f"session={record['session_id']}", client_id=record["client_id"])
        return record["session_id"]

    def logout(self, session_id):
        record = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation("LOGOUT", user=record["username"], result="SUCCESS",
                      client_id=record["client_id"])

    def resolve_access(self, session_id, file_name, operation):
        """Resolve a file name for the current user and verify permission."""
        record = self._session(session_id)
        return self._resolve_checked(record["username"], file_name, operation)

    # ------------------------------------------------------------------
    # file operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        record = self._session(session_id)
        username, client_id = record["username"], record["client_id"]
        with _audited("CREATE_FILE", username, file_name, client_id):
            name = validate_file_name(file_name)
            if permission not in config.PERMISSION_LEVELS:
                raise DFSError("Invalid permission level. Use full, writable, readonly or private.")
            file_id = f"{username}_{name}"
            with self._file_op(file_id, client_id, "CREATE_FILE", True):
                if self.index.get(file_id) is not None:
                    raise DFSError("File already exists.")
                replicas = self.storage.write(username, file_id, b"")
                self.index.put(file_id, _new_meta(username, name, 0, sha256_bytes(b""), replicas))
                set_level(file_id, permission)
        log_operation("CREATE_FILE", user=username, target=name, result="SUCCESS",
                      detail=f"permission={permission} replicas={','.join(replicas)}",
                      client_id=client_id)

    def read_file(self, session_id, file_name):
        record = self._session(session_id)
        username, client_id = record["username"], record["client_id"]
        with _audited("READ_FILE", username, file_name, client_id):
            file_id = self._resolve_checked(username, file_name, "read")
            meta = self._meta(file_id)
            owner = meta.get("owner", "")
            sha = meta.get("sha256")
            with self._file_op(file_id, client_id, "READ_FILE", False):
                data = self.storage.read(owner, file_id, sha)
            self._heal(owner, file_id, sha, client_id)
        log_operation("READ_FILE", user=username, target=file_name, result="SUCCESS",
                      detail=f"file_id={file_id} bytes={len(data)}", client_id=client_id)
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        username, client_id = record["username"], record["client_id"]
        with _audited("WRITE_FILE", username, file_name, client_id):
            file_id = self._resolve_checked(username, file_name, "write")
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise DFSError(f"File exceeds the maximum size of {self.max_file_size // 1024}KB.")
            with self._file_op(file_id, client_id, "WRITE_FILE", True):
                meta = self._meta(file_id)
                replicas = self.storage.write(meta.get("owner", ""), file_id, data)
                meta.update(size=len(data), sha256=sha256_bytes(data),
                            updated=_now(), replicas=replicas)
                self.index.put(file_id, meta)
        self.invalidate_caches(file_id)
        log_operation("WRITE_FILE", user=username, target=file_name, result="SUCCESS",
                      detail=f"file_id={file_id} bytes={len(data)}", client_id=client_id)
        return file_id

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        username, client_id = record["username"], record["client_id"]
        with _audited("DELETE_FILE", username, file_name, client_id):
            file_id = self._resolve_checked(username, file_name, "delete")
            with self._file_op(file_id, client_id, "DELETE_FILE", True):
                meta = self._meta(file_id)
                self.storage.remove(meta.get("owner", ""), file_id)
                self.index.delete(file_id)
                remove_level(file_id)
        self.invalidate_caches(file_id)
        log_operation("DELETE_FILE", user=username, target=file_name, result="SUCCESS",
                      detail=f"file_id={file_id}", client_id=client_id)

    def search(self, session_id, keyword):
        record = self._session(session_id)
        username, client_id = record["username"], record["client_id"]
        needle = keyword.lower()
        cache_dir = config.client_cache_dir(client_id)
        results = []
        for file_id, meta in sorted(self.index.all().items()):
            name = meta.get("name", file_id)
            if needle not in name.lower():
                continue
            owner = meta.get("owner", "")
            if not can_access(username, owner, file_id, "read"):
                continue
            locations = []
            if os.path.isfile(os.path.join(cache_dir, file_id)):
                locations.append("cache")
            for server in self.storage.server_names:
                if self.storage.is_online(server) and os.path.isfile(
                        self.storage.replica_path(server, owner, file_id)):
                    locations.append(server)
            results.append({"file_id": file_id, "name": name, "owner": owner,
                            "locations": locations})
        log_operation("SEARCH", user=username, target=keyword, result="SUCCESS",
                      detail=f"matches={len(results)}", client_id=client_id)
        return results

    def list_files(self, session_id, owner=None):
        record = self._session(session_id)
        username, client_id = record["username"], record["client_id"]
        target = owner or username
        rows = []
        for file_id, meta in sorted(self.index.all().items()):
            if meta.get("owner") != target:
                continue
            if not can_access(username, target, file_id, "read"):
                continue
            states = self.storage.replica_states(target, file_id, meta.get("sha256"))
            rows.append({
                "name": meta.get("name", file_id),
                "file_id": file_id,
                "owner": target,
                "size": meta.get("size", 0),
                "permission": get_level(file_id) or "private",
                "replicas": states,
                "status": "healthy" if _healthy(states) else "degraded",
            })
        log_operation("LIST_FILES", user=username, target=target, result="SUCCESS",
                      detail=f"count={len(rows)}", client_id=client_id)
        return rows

    def integrity(self, session_id):
        record = self._session(session_id)
        username, client_id = record["username"], record["client_id"]
        results = []
        for file_id, meta in sorted(self.index.all().items()):
            owner = meta.get("owner", "")
            sha = meta.get("sha256")
            states = self.storage.replica_states(owner, file_id, sha)
            if _healthy(states):
                result = "CONSISTENT"
            else:
                try:
                    with self._file_op(file_id, client_id, "INTEGRITY_CHECK", True):
                        self.storage.recover(owner, file_id, sha)
                    states = self.storage.replica_states(owner, file_id, sha)
                    result = "REPAIRED" if _healthy(states) else "DEGRADED"
                except BusyError:
                    result = "BUSY"
                except StorageError:
                    result = "LOST"
            results.append({
                "file_id": file_id,
                "name": meta.get("name", file_id),
                "owner": owner,
                "states": states,
                "result": result,
            })
        log_operation("INTEGRITY_CHECK", user=username, result="SUCCESS",
                      detail=f"files={len(results)}", client_id=client_id)
        return results

    def invalidate_caches(self, file_id):
        """Remove stale copies of a file from every client cache."""
        if not os.path.isdir(config.CLIENTS_DIR):
            return
        for entry in os.listdir(config.CLIENTS_DIR):
            path = os.path.join(config.CLIENTS_DIR, entry, "cache", file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    # ------------------------------------------------------------------
    # system management
    # ------------------------------------------------------------------
    def status(self):
        active = self.sessions.active()
        health = self.storage.health()
        files = self.index.all()
        servers = {s: {"online": health.get(s, False), "replicas": 0}
                   for s in self.storage.server_names}
        distribution = {}
        for file_id, meta in sorted(files.items()):
            owner = meta.get("owner", "")
            present = []
            for server in self.storage.server_names:
                if health.get(server) and os.path.isfile(
                        self.storage.replica_path(server, owner, file_id)):
                    present.append(server)
                    servers[server]["replicas"] += 1
            distribution[file_id] = present
        return {
            "max_clients": self.max_clients,
            "active_sessions": [{"username": s.get("username"), "client_id": s.get("client_id")}
                                for s in active],
            "servers": servers,
            "file_count": len(files),
            "distribution": distribution,
        }

    def init_system(self):
        config.ensure_default_config()
        config.ensure_base_dirs()
        self.storage.ensure_server_dirs()
        log_operation("INIT_SYSTEM", result="SUCCESS")

    def cleanup_data(self):
        """Delete user data (servers/, clients/, logs/) and keep config/ files."""
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            _clear_directory(directory)
        write_json_atomic(config.FILES_FILE, {})
        write_json_atomic(config.PERMISSIONS_FILE, {})
        config.ensure_base_dirs()
        self.storage.ensure_server_dirs()
        log_operation("CLEANUP", result="SUCCESS")
