"""Proxy server: the mediator between clients and storage servers."""
import os
import shutil
from contextlib import contextmanager
from datetime import datetime

from distributed_fs.config import ensure_system_layout, load_system_config, load_users
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.paths import CLIENTS_DIR, FILE_INDEX_FILE, LOGS_DIR, SERVERS_DIR, lock_path
from distributed_fs.permissions import is_allowed, normalize_permission
from distributed_fs.protocol import Response
from distributed_fs.session import SessionManager
from distributed_fs.storage import OK_STATES, StorageCluster, sha256_hex, validate_file_name

BUSY_FILE_MESSAGE = "File is being written by another process. Please retry later."
BUSY_SYSTEM_MESSAGE = "System is busy. Please retry later."


def _now():
    return datetime.now().isoformat(timespec="seconds")


class Proxy:
    def __init__(self):
        ensure_system_layout()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.stale_timeout = float(self.system_config["lock_stale_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.cluster = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config)
        self.queue = OperationQueue(self.timeout, self.stale_timeout)

    # ------------------------------------------------------------------ helpers

    @contextmanager
    def _guard(self, resource, busy_message, shared=False, wait=None):
        timeout = self.timeout if wait is None else wait
        lock = FileLock(lock_path(resource), shared=shared, timeout=timeout, stale_timeout=self.stale_timeout)
        if not lock.acquire():
            raise FSError(busy_message, 409)
        try:
            yield
        finally:
            lock.release()

    @contextmanager
    def _queued(self, file_id, client_id, operation):
        entry = self.queue.enqueue(file_id, client_id, operation)
        status = "failed"
        try:
            yield
            status = "completed"
        finally:
            self.queue.complete(file_id, entry, status)

    def _session(self, session_id):
        session = self.sessions.get_session(session_id) if session_id else None
        if session is None:
            raise FSError("Please login first.", 401)
        return session

    def _load_index(self):
        return read_json(FILE_INDEX_FILE, {"files": {}}).get("files", {})

    def _save_index(self, files):
        write_json(FILE_INDEX_FILE, {"files": files})

    def _find_file(self, files, username, file_name):
        """Own file of that name first, otherwise another user's file of that name."""
        own_id = f"{username}_{file_name}"
        if own_id in files:
            return own_id
        for file_id in sorted(files):
            if files[file_id].get("file_name") == file_name:
                return file_id
        return None

    def _authorize(self, username, file_name, operation):
        validate_file_name(file_name)
        files = self._load_index()
        file_id = self._find_file(files, username, file_name)
        if file_id is None:
            raise FSError("File not found.", 404)
        meta = files[file_id]
        allowed = is_allowed(username, meta["owner"], meta["permission"], operation)
        log_permission_check(username, operation, file_id, meta["permission"], allowed)
        if not allowed:
            raise FSError("Permission denied.", 403)
        return file_id, meta

    def _fail(self, user, operation, target, exc):
        log_operation(user, operation, target, "FAILED", exc.message)

    def _sync_replicas(self, file_id, present):
        """Record the replica locations actually holding the file (best effort)."""
        try:
            with self._guard("file_index", BUSY_SYSTEM_MESSAGE, wait=0):
                files = self._load_index()
                if file_id in files and files[file_id].get("replicas") != present:
                    files[file_id]["replicas"] = present
                    self._save_index(files)
        except FSError:
            pass

    # ------------------------------------------------------------- session API

    def login(self, username, password, client_id="client"):
        users = load_users()
        if users.get(username) != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.", 401)
        try:
            session = self.sessions.open_session(username, client_id)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", exc.message)
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session['session_id']}")
        return session["session_id"]

    def logout(self, session_id):
        session = self.sessions.get_session(session_id)
        if session is None:
            return False
        self.sessions.close_session(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")
        return True

    def authorize(self, session_id, file_name, operation):
        """Run the permission check for an operation; returns the internal file id."""
        session = self._session(session_id)
        file_id, _ = self._authorize(session["username"], file_name, operation)
        return file_id

    # -------------------------------------------------------------- file API

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        level = normalize_permission(permission)
        target = file_name
        try:
            validate_file_name(file_name)
            if level is None:
                raise FSError("Invalid permission. Use writable, readonly, or private.", 400)
            file_id = f"{user}_{file_name}"
            target = file_id
            with self._queued(file_id, session["client_id"], "CREATE"):
                with self._guard(file_id, BUSY_FILE_MESSAGE, wait=0):
                    with self._guard("file_index", BUSY_SYSTEM_MESSAGE):
                        files = self._load_index()
                        if file_id in files:
                            raise FSError("File already exists.", 409)
                        written = self.cluster.write_replicas(user, file_id, b"")
                        now = _now()
                        files[file_id] = {
                            "file_id": file_id,
                            "file_name": file_name,
                            "owner": user,
                            "permission": level,
                            "size": 0,
                            "checksum": sha256_hex(b""),
                            "created": now,
                            "modified": now,
                            "replicas": written,
                        }
                        self._save_index(files)
        except FSError as exc:
            self._fail(user, "CREATE_FILE", target, exc)
            raise
        log_operation(user, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id = None
        try:
            file_id, meta = self._authorize(user, file_name, "read")
            with self._guard(file_id, BUSY_FILE_MESSAGE, shared=True):
                states, data = self.cluster.reconcile(meta["owner"], file_id, meta["checksum"])
                if data is None:
                    raise FSError("File data is unavailable on all storage servers.", 503)
                self._sync_replicas(file_id, [sid for sid, st in states.items() if st in OK_STATES])
        except FSError as exc:
            self._fail(user, "READ_FILE", file_id or file_name, exc)
            raise
        log_operation(user, "READ_FILE", file_id, "SUCCESS", f"size={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        data = content.encode("utf-8")
        file_id = None
        try:
            if len(data) > self.max_file_size:
                raise FSError(f"File exceeds the {self.max_file_size // 1024}KB size limit.", 400)
            file_id, _ = self._authorize(user, file_name, "write")
            with self._queued(file_id, session["client_id"], "WRITE"):
                with self._guard(file_id, BUSY_FILE_MESSAGE, wait=0):
                    with self._guard("file_index", BUSY_SYSTEM_MESSAGE):
                        files = self._load_index()
                        meta = files.get(file_id)
                        if meta is None:
                            raise FSError("File not found.", 404)
                        written = self.cluster.write_replicas(meta["owner"], file_id, data)
                        meta["size"] = len(data)
                        meta["checksum"] = sha256_hex(data)
                        meta["modified"] = _now()
                        meta["replicas"] = written
                        self._save_index(files)
        except FSError as exc:
            self._fail(user, "WRITE_FILE", file_id or file_name, exc)
            raise
        log_operation(user, "WRITE_FILE", file_id, "SUCCESS", f"size={len(data)}")

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id = None
        try:
            file_id, _ = self._authorize(user, file_name, "delete")
            with self._queued(file_id, session["client_id"], "DELETE"):
                with self._guard(file_id, BUSY_FILE_MESSAGE, wait=0):
                    with self._guard("file_index", BUSY_SYSTEM_MESSAGE):
                        files = self._load_index()
                        meta = files.get(file_id)
                        if meta is None:
                            raise FSError("File not found.", 404)
                        self.cluster.remove(meta["owner"], file_id)
                        del files[file_id]
                        self._save_index(files)
        except FSError as exc:
            self._fail(user, "DELETE_FILE", file_id or file_name, exc)
            raise
        log_operation(user, "DELETE_FILE", file_id, "SUCCESS")

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = keyword.lower()
        files = self._load_index()
        results = []
        for file_id in sorted(files):
            meta = files[file_id]
            if needle not in meta["file_name"].lower():
                continue
            if not is_allowed(user, meta["owner"], meta["permission"], "read"):
                continue
            results.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "locations": self.cluster.locations(meta["owner"], file_id),
            })
        log_operation(user, "SEARCH", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        files = self._load_index()
        rows = []
        for file_id in sorted(files):
            meta = files[file_id]
            if meta["owner"] != target:
                continue
            if not is_allowed(user, target, meta["permission"], "read"):
                continue
            rows.append({
                "file_id": file_id,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "size": meta.get("size", 0),
                "distribution": self.cluster.distribution(meta["owner"], file_id),
            })
        log_operation(user, "LIST_FILES", target, "SUCCESS", f"count={len(rows)}")
        return rows

    def integrity(self, session_id=None):
        user = self._session(session_id)["username"] if session_id else "SYSTEM"
        report = []
        with self._guard("file_index", BUSY_SYSTEM_MESSAGE):
            files = self._load_index()
            for file_id in sorted(files):
                meta = files[file_id]
                states, data = self.cluster.reconcile(meta["owner"], file_id, meta["checksum"])
                if data is None:
                    status = "LOST"
                elif all(st in OK_STATES for st in states.values()):
                    status = "CONSISTENT"
                else:
                    status = "INCONSISTENT"
                meta["replicas"] = [sid for sid, st in states.items() if st in OK_STATES]
                report.append({
                    "file_id": file_id,
                    "file_name": meta["file_name"],
                    "owner": meta["owner"],
                    "replicas": states,
                    "status": status,
                })
            self._save_index(files)
        log_operation(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}")
        return report

    # ---------------------------------------------------------- system API

    def system_status(self):
        files = self._load_index()
        servers = []
        for srv in self.cluster.servers:
            replicas = sum(1 for fid, meta in files.items() if srv.has_replica(meta["owner"], fid))
            servers.append({
                "server_id": srv.server_id,
                "healthy": srv.is_healthy(),
                "replicas": replicas,
            })
        return {
            "active_sessions": self.sessions.active_count(),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "file_count": len(files),
        }

    def config_summary(self):
        return {
            "storage_server_count": len(self.cluster.servers),
            "max_clients": self.sessions.max_clients,
            "cache_capacity": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.timeout),
        }

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/ while keeping config/."""
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                path = os.path.join(base, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_system_layout()

    # ------------------------------------------------------ protocol dispatch

    def execute(self, request):
        """Dispatch a protocol Request and return a Response."""
        try:
            return Response(200, "OK", self._dispatch(request))
        except FSError as exc:
            return Response(exc.status_code, exc.message, None)

    def _dispatch(self, request):
        p = request.parameters or {}
        op = request.operation_type
        sid = p.get("session_id")
        file_name = p.get("file_name", request.target_file)
        if op == "login":
            return self.login(p.get("username", ""), p.get("password", ""), p.get("client_id", "proxy-client"))
        if op == "logout":
            return self.logout(sid)
        if op == "create":
            return self.create_file(sid, file_name, p.get("permission", ""))
        if op == "read":
            return self.read_file(sid, file_name)
        if op == "write":
            return self.write_file(sid, file_name, p.get("content", ""))
        if op == "delete":
            return self.delete_file(sid, file_name)
        if op == "search":
            return self.search(sid, p.get("keyword", ""))
        if op == "ls":
            return self.list_files(sid, p.get("owner"))
        if op == "integrity":
            return self.integrity(sid)
        if op == "status":
            return self.system_status()
        if op == "config":
            return self.config_summary()
        raise FSError(f"Unknown operation: {op}", 400)
