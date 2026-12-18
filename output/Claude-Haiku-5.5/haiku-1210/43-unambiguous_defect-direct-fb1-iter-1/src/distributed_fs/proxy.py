"""Proxy server: validates sessions, enforces permissions, coordinates storage."""

import contextlib
import os
import re
import shutil
import time

from distributed_fs.config_manager import (
    ensure_default_configs,
    load_system_config,
    verify_user,
)
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock
from distributed_fs.metadata import MetadataStore
from distributed_fs.op_queue import OperationQueue
from distributed_fs.oplog import log_event, log_permission_check
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOCKS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_layout,
)
from distributed_fs.permissions import (
    OP_DELETE,
    OP_READ,
    OP_WRITE,
    PermissionStore,
    is_allowed,
    validate_level,
)
from distributed_fs.session_manager import SessionManager
from distributed_fs.storage import StorageCluster, sha256_bytes

BUSY_FILE_MESSAGE = "File is being written by another process. Please retry later."
SYSTEM_BUSY_MESSAGE = "System is busy. Please retry later."
_NAME_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\- ]{0,127}")


def validate_file_name(name):
    if not name or not _NAME_PATTERN.fullmatch(name) or name.endswith((".", " ")):
        raise FSError("Invalid file name. Use letters, digits, '_', '-', '.' or spaces (max 128 characters).")
    return name


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        target = os.path.join(path, name)
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target, ignore_errors=True)
            else:
                os.remove(target)
        except OSError:
            pass


def _directory_size(paths):
    total = 0
    for base in paths:
        for root, _dirs, files in os.walk(base):
            for name in files:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                except OSError:
                    pass
    return total


class Proxy:
    """Single entry point used by clients."""

    def __init__(self):
        ensure_default_configs()
        self.system_config = load_system_config()
        ensure_layout(self.system_config["storage_servers"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.lock_wait = float(self.system_config["lock_wait"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.max_total_storage = int(self.system_config["max_total_storage"])
        self.max_clients = int(self.system_config["max_clients"])
        self.storage = StorageCluster(self.system_config["storage_servers"], self.system_config["replicas"])
        self.sessions = SessionManager(self.max_clients, self.operation_timeout)
        self.metadata = MetadataStore()
        self.permissions = PermissionStore()
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ helpers

    @contextlib.contextmanager
    def _resource_lock(self, file_id, shared=False):
        lock = FileLock(
            os.path.join(LOCKS_DIR, f"file_{file_id}.lock"),
            stale_timeout=self.operation_timeout,
            timeout=self.lock_wait,
            shared=shared,
        )
        if not lock.acquire():
            raise FSError(BUSY_FILE_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    @contextlib.contextmanager
    def _meta_lock(self):
        lock = FileLock(
            os.path.join(LOCKS_DIR, "metadata.lock"),
            stale_timeout=self.operation_timeout,
            timeout=5.0,
        )
        if not lock.acquire():
            raise FSError(SYSTEM_BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _require_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        session = self.sessions.get_session(session_id)
        if session is None:
            raise FSError("Session is no longer valid. Please login again.")
        return session

    def _resolve(self, user, file_name):
        """Own file first; otherwise another user's file of that name."""
        own = self.metadata.get(f"{user}_{file_name}")
        if own:
            return own
        others = sorted(
            (r for r in self.metadata.find_by_name(file_name) if r.get("owner") != user),
            key=lambda r: r["file_id"],
        )
        if others:
            return others[0]
        direct = self.metadata.get(file_name)
        return direct

    def _check_permission(self, user, record, operation):
        level = self.permissions.get(record["file_id"])
        allowed = is_allowed(user, record["owner"], level, operation)
        log_permission_check(user, operation, record["file_id"], level, allowed)
        if not allowed:
            raise FSError("Permission denied.")

    def _tracked(self, session, operation, target, action, detail="-"):
        """Run a mutating operation with an operation queue entry and logging."""
        user = session["username"]
        queue_path = self.queue.submit(session["client_id"], operation, target)
        try:
            result = action()
        except Exception as exc:
            self.queue.complete(queue_path, "failed")
            message = exc.message if isinstance(exc, FSError) else str(exc)
            log_event(user, operation, target, "FAILED", message)
            raise
        self.queue.complete(queue_path, "done")
        log_event(user, operation, target, "SUCCESS", detail)
        return result

    def _describe(self, record):
        level = self.permissions.get(record["file_id"])
        return {
            "file_id": record["file_id"],
            "name": record.get("name", ""),
            "owner": record["owner"],
            "size": record.get("size", 0),
            "permission": level,
            "locations": self.storage.locations(record["owner"], record["file_id"]),
        }

    # ------------------------------------------------------------ session API

    def login(self, username, password, client_id=None):
        client_id = os.getpid() if client_id is None else client_id
        if not verify_user(username, password):
            log_event(username or "-", "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.open_session(username, client_id)
        except FSError as exc:
            log_event(username, "LOGIN_FAILED", "-", "FAILED", exc.message)
            raise
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get_session(session_id)
        if session is None:
            raise FSError("Not logged in.")
        self.sessions.close_session(session_id)
        log_event(session["username"], "LOGOUT", "-", "SUCCESS", f"session={session_id}")
        return "Logged out successfully."

    # -------------------------------------------------------------- file API

    def create_file(self, session_id, file_name, permission="full"):
        session = self._require_session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        validate_level(permission)
        file_id = f"{user}_{file_name}"

        def action():
            with self._resource_lock(file_id):
                with self._meta_lock():
                    if self.metadata.get(file_id) is not None:
                        raise FSError("File already exists.")
                    written = self.storage.write_replicas(user, file_id, b"")
                    now = time.time()
                    self.metadata.put(file_id, {
                        "file_id": file_id,
                        "name": file_name,
                        "owner": user,
                        "created": now,
                        "modified": now,
                        "size": 0,
                        "sha256": sha256_bytes(b""),
                    })
                    self.permissions.set(file_id, permission)
                return written

        self._tracked(session, "CREATE_FILE", file_id, action, detail=f"permission={permission}")
        return file_id

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        record = self._resolve(user, file_name)
        if record is None:
            log_event(user, "READ_FILE", file_name, "FAILED", "file not found")
            raise FSError("File not found.")
        self._check_permission(user, record, OP_READ)
        file_id = record["file_id"]
        with self._resource_lock(file_id, shared=True):
            current = self.metadata.get(file_id) or record
            try:
                data, _statuses, repaired = self.storage.get_and_repair(
                    current["owner"], file_id, current["sha256"]
                )
            except FSError as exc:
                log_event(user, "READ_FILE", file_id, "FAILED", exc.message)
                raise
        if repaired:
            log_event(user, "RECOVER_REPLICA", file_id, "SUCCESS", "servers=" + ",".join(repaired))
        log_event(user, "READ_FILE", file_id, "SUCCESS", f"bytes={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        if not isinstance(content, str):
            content = str(content)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError(f"File exceeds the {self.max_file_size // 1024}KB size limit.")
        record = self._resolve(user, file_name)
        if record is None:
            log_event(user, "WRITE_FILE", file_name, "FAILED", "file not found")
            raise FSError("File not found.")
        self._check_permission(user, record, OP_WRITE)
        file_id = record["file_id"]

        def action():
            with self._resource_lock(file_id):
                self.storage.write_replicas(record["owner"], file_id, data)
                with self._meta_lock():
                    current = self.metadata.get(file_id) or record
                    current["size"] = len(data)
                    current["sha256"] = sha256_bytes(data)
                    current["modified"] = time.time()
                    self.metadata.put(file_id, current)

        self._tracked(session, "WRITE_FILE", file_id, action, detail=f"bytes={len(data)}")

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        record = self._resolve(user, file_name)
        if record is None:
            log_event(user, "DELETE_FILE", file_name, "FAILED", "file not found")
            raise FSError("File not found.")
        self._check_permission(user, record, OP_DELETE)
        file_id = record["file_id"]

        def action():
            with self._resource_lock(file_id):
                self.storage.delete_replicas(record["owner"], file_id)
                with self._meta_lock():
                    self.metadata.delete(file_id)
                    self.permissions.remove(file_id)

        self._tracked(session, "DELETE_FILE", file_id, action)

    def search(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        kw = str(keyword).strip().lower()
        if not kw:
            raise FSError("Search keyword is required.")
        results = []
        for record in sorted(self.metadata.all().values(), key=lambda r: r["file_id"]):
            if kw not in record.get("name", "").lower():
                continue
            level = self.permissions.get(record["file_id"])
            if not is_allowed(user, record["owner"], level, OP_READ):
                continue
            results.append(self._describe(record))
        log_event(user, "SEARCH_FILES", kw, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        user = session["username"]
        target = owner or user
        records = []
        for record in sorted(self.metadata.all().values(), key=lambda r: r["file_id"]):
            if record["owner"] != target:
                continue
            level = self.permissions.get(record["file_id"])
            if target != user and not is_allowed(user, target, level, OP_READ):
                continue
            records.append(self._describe(record))
        log_event(user, "LIST_FILES", target, "SUCCESS", f"files={len(records)}")
        return records

    # ------------------------------------------------------- integrity / status

    def _check_record(self, record):
        file_id = record["file_id"]
        owner = record["owner"]
        expected = record["sha256"]
        try:
            with self._resource_lock(file_id):
                before = self.storage.inspect(owner, file_id, expected)
                if all(v == "ok" for v in before.values()):
                    status, after = "consistent", before
                else:
                    try:
                        _data, _st, repaired = self.storage.get_and_repair(owner, file_id, expected)
                        after = self.storage.inspect(owner, file_id, expected)
                        if all(v == "ok" for v in after.values()):
                            status = "repaired" if repaired else "consistent"
                        else:
                            status = "degraded"
                    except FSError:
                        status, after = "lost", before
        except FSError:
            return {"file_id": file_id, "owner": owner, "status": "busy", "replicas": {}}
        return {"file_id": file_id, "owner": owner, "status": status, "replicas": after}

    def integrity_check(self, session_id=None):
        user = self._require_session(session_id)["username"] if session_id else "system"
        reports = [self._check_record(r) for r in sorted(self.metadata.all().values(), key=lambda r: r["file_id"])]
        issues = sum(1 for r in reports if r["status"] not in ("consistent", "repaired"))
        log_event(user, "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(reports)} issues={issues}")
        return reports

    def status(self):
        active = [
            {
                "session_id": s["session_id"],
                "username": s["username"],
                "client_id": s["client_id"],
                "login_time": s["login_time"],
            }
            for s in self.sessions.active_sessions()
        ]
        files = {}
        for record in sorted(self.metadata.all().values(), key=lambda r: r["file_id"]):
            files[record["file_id"]] = {
                "owner": record["owner"],
                "permission": self.permissions.get(record["file_id"]),
                "locations": self.storage.locations(record["owner"], record["file_id"]),
            }
        usage = _directory_size([SERVERS_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR])
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "storage_servers": self.storage.health(),
            "files": files,
            "storage_bytes": usage,
            "storage_limit_bytes": self.max_total_storage,
        }

    def config(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "storage_servers": list(self.storage.server_names),
            "replicas": self.storage.replicas,
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
            "max_file_size": self.max_file_size,
        }

    # ------------------------------------------------------------ system API

    def init_system(self):
        ensure_layout(self.system_config["storage_servers"])
        ensure_default_configs()
        log_event("system", "SYSTEM_INIT", "-", "SUCCESS", "directories created")
        return "System initialized."

    def cleanup(self):
        with self._meta_lock():
            for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
                _clear_directory(directory)
            self.permissions.reset()
        ensure_layout(self.system_config["storage_servers"])
        log_event("system", "SYSTEM_CLEANUP", "-", "SUCCESS", "user data removed")
        return "System cleaned up."
