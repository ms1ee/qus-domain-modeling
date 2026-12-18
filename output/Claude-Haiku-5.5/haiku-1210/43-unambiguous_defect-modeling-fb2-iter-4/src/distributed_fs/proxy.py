"""Proxy server: authentication, sessions, permissions, replicas, queueing and caching coordination."""
import os
import re
import shutil

from distributed_fs.config import ensure_default_config, load_system_config, load_users
from distributed_fs.errors import ProxyError
from distributed_fs.logger import log_operation
from distributed_fs.oper_queue import OperationQueue
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    STORAGE_SERVER_NAMES,
    ensure_base_dirs,
)
from distributed_fs.protocol import (
    STATUS_BAD_REQUEST,
    STATUS_BUSY,
    STATUS_CONFLICT,
    STATUS_FORBIDDEN,
    STATUS_NOT_FOUND,
    STATUS_OK,
    STATUS_UNAUTHORIZED,
    STATUS_UNAVAILABLE,
    Request,
    Response,
    now_iso,
)
from distributed_fs.resource_lock import ResourceLock
from distributed_fs.session import SessionStore
from distributed_fs.storage import (
    MetadataStore,
    PermissionStore,
    ReplicaManager,
    StorageServer,
    file_lock_name,
    make_file_id,
    sha256_text,
)

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
PERMISSION_RULES = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}
FILE_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,100}")
SYSTEM_USER = "system"


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_default_config()
        cfg = load_system_config()
        self.timeout = int(cfg["operation_timeout"])
        self.max_file_size = int(cfg["max_file_size"])
        self.system_config = {
            "cache_size": int(cfg["cache_capacity"]),
            "max_clients": int(cfg["max_clients"]),
            "operation_timeout": self.timeout,
            "storage_server_count": len(STORAGE_SERVER_NAMES),
            "max_file_size": self.max_file_size,
        }
        self.sessions = SessionStore(self.system_config["max_clients"], self.timeout)
        self.queue = OperationQueue()
        self.replicas = ReplicaManager([StorageServer(n) for n in STORAGE_SERVER_NAMES])
        self.metadata = MetadataStore(self.timeout)
        self.permissions = PermissionStore(self.timeout)

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        if not session_id:
            raise ProxyError("Please login first.", STATUS_UNAUTHORIZED)
        session = self.sessions.get(session_id)
        if session is None:
            raise ProxyError("Session is invalid or expired. Please login again.", STATUS_UNAUTHORIZED)
        return session

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not FILE_NAME_RE.fullmatch(file_name):
            raise ProxyError("Invalid file name. Use letters, digits, '.', '_' or '-' "
                             "(max 100 characters).", STATUS_BAD_REQUEST)

    def _resolve(self, session, file_name):
        """Own file of that name first, otherwise another user's file of that name."""
        own_id = make_file_id(session["username"], file_name)
        entry = self.metadata.get(own_id)
        if entry is not None:
            return own_id, entry
        for fid, candidate in sorted(self.metadata.all().items()):
            if candidate.get("file_name") == file_name:
                return fid, candidate
        raise ProxyError("File not found.", STATUS_NOT_FOUND)

    def _can(self, session, fid, entry, operation):
        if session["username"] == entry["owner"]:
            return True
        level = self.permissions.get(fid)
        return operation in PERMISSION_RULES.get(level, frozenset())

    def _check_permission(self, session, fid, entry, operation, ctx):
        user = session["username"]
        level = self.permissions.get(fid)
        ctx["permission"] = level
        if user == entry["owner"]:
            allowed, verification = True, "OWNER"
        else:
            allowed = operation in PERMISSION_RULES.get(level, frozenset())
            verification = "GRANTED" if allowed else "DENIED"
        ctx["verification"] = verification
        log_operation(user, "PERMISSION_CHECK", fid,
                      f"requested={operation} result={'allowed' if allowed else 'denied'}",
                      level, verification)
        if not allowed:
            raise ProxyError("Permission denied.", STATUS_FORBIDDEN)

    @staticmethod
    def _new_entry(file_name, owner, content):
        now = now_iso()
        return {
            "file_name": file_name,
            "owner": owner,
            "created": now,
            "modified": now,
            "size": len(content.encode("utf-8")),
            "sha256": sha256_text(content),
        }

    def _describe(self, fid, entry):
        return {
            "file_id": fid,
            "file_name": entry["file_name"],
            "owner": entry["owner"],
            "permission": self.permissions.get(fid),
            "size": entry.get("size", 0),
            "modified": entry.get("modified", "-"),
            "locations": self.replicas.locations(entry["owner"], fid),
        }

    def _fetch(self, owner, fid, sha):
        """Read a verified copy; repair replicas when the file is not being written."""
        lock = ResourceLock(file_lock_name(fid), str(os.getpid()), timeout=self.timeout, wait=0)
        try:
            with lock:
                return self.replicas.synchronize(owner, fid, sha, repair=True)
        except ProxyError as exc:
            if exc.code != STATUS_BUSY:
                raise
        return self.replicas.synchronize(owner, fid, sha, repair=False)

    def _run(self, session_id, operation, target, func, system=False):
        """Queue the request, execute func(session, ctx), record the outcome in the log."""
        if system:
            session = {"username": SYSTEM_USER, "client_id": "system"}
        else:
            session = self._session(session_id)
        user = session["username"]
        request = Request.create(session["client_id"], operation, user, target)
        queue_path = self.queue.enqueue(request)
        ctx = {"target": target or "-", "permission": "-", "verification": "-"}
        try:
            data = func(session, ctx)
        except ProxyError as exc:
            error = exc
        except OSError as exc:
            error = ProxyError(f"Storage error: {exc}", STATUS_UNAVAILABLE)
        else:
            self.queue.complete(queue_path, Response(STATUS_OK, "OK"))
            log_operation(user, operation, ctx["target"], "success",
                          ctx["permission"], ctx["verification"])
            return data
        self.queue.complete(queue_path, Response(error.code, error.message))
        log_operation(user, operation, ctx["target"], f"failed: {error.message}",
                      ctx["permission"], ctx["verification"])
        raise error

    # ------------------------------------------------------- session management

    def login(self, username, password):
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "failed: invalid credentials")
            raise ProxyError("Invalid username or password.", STATUS_UNAUTHORIZED)
        pid = os.getpid()
        client_id = f"client_{pid}"
        try:
            session_id = self.sessions.register(username, client_id, pid)
        except ProxyError as exc:
            log_operation(username, "LOGIN_FAILED", "-", f"failed: {exc.message}")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "success")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "success")

    # ------------------------------------------------------------ file operations

    def create_file(self, session_id, file_name, permission):
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise ProxyError("Invalid permission level. Use full, writable, readonly or private.",
                             STATUS_BAD_REQUEST)

        def func(session, ctx):
            user = session["username"]
            fid = make_file_id(user, file_name)
            ctx["target"] = fid
            ctx["permission"] = permission
            with ResourceLock(file_lock_name(fid), str(os.getpid()), timeout=self.timeout, wait=0):
                if self.metadata.get(fid) is not None:
                    raise ProxyError("File already exists.", STATUS_CONFLICT)
                self.replicas.write(user, fid, "")
                self.metadata.put(fid, self._new_entry(file_name, user, ""))
                self.permissions.set(fid, permission)
            return None

        return self._run(session_id, "CREATE_FILE", file_name, func)

    def read_file(self, session_id, file_name):
        self._validate_name(file_name)

        def func(session, ctx):
            fid, entry = self._resolve(session, file_name)
            ctx["target"] = fid
            self._check_permission(session, fid, entry, "read", ctx)
            content, _states, repaired = self._fetch(entry["owner"], fid, entry["sha256"])
            if repaired:
                log_operation(session["username"], "RECOVERY", fid,
                              f"recovered replicas: {', '.join(repaired)}")
            return content

        return self._run(session_id, "READ_FILE", file_name, func)

    def write_file(self, session_id, file_name, content):
        self._validate_name(file_name)
        if len(content.encode("utf-8")) > self.max_file_size:
            raise ProxyError("File exceeds the 500KB size limit.", STATUS_BAD_REQUEST)

        def func(session, ctx):
            fid, entry = self._resolve(session, file_name)
            ctx["target"] = fid
            self._check_permission(session, fid, entry, "write", ctx)
            with ResourceLock(file_lock_name(fid), str(os.getpid()), timeout=self.timeout, wait=0):
                self.replicas.write(entry["owner"], fid, content)
                self.metadata.put(fid, dict(
                    entry,
                    size=len(content.encode("utf-8")),
                    sha256=sha256_text(content),
                    modified=now_iso(),
                ))
            return None

        return self._run(session_id, "WRITE_FILE", file_name, func)

    def delete_file(self, session_id, file_name):
        self._validate_name(file_name)

        def func(session, ctx):
            fid, entry = self._resolve(session, file_name)
            ctx["target"] = fid
            self._check_permission(session, fid, entry, "delete", ctx)
            with ResourceLock(file_lock_name(fid), str(os.getpid()), timeout=self.timeout, wait=0):
                self.replicas.delete(entry["owner"], fid)
                self.metadata.remove(fid)
                self.permissions.remove(fid)
            return None

        return self._run(session_id, "DELETE_FILE", file_name, func)

    def search_files(self, session_id, keyword):
        keyword = (keyword or "").strip()
        if not keyword:
            raise ProxyError("Keyword must not be empty.", STATUS_BAD_REQUEST)

        def func(session, ctx):
            needle = keyword.lower()
            results = []
            for fid, entry in sorted(self.metadata.all().items()):
                if needle in entry["file_name"].lower() and self._can(session, fid, entry, "read"):
                    results.append(self._describe(fid, entry))
            return results

        return self._run(session_id, "SEARCH_FILES", keyword, func)

    def list_files(self, session_id, owner=None):
        def func(session, ctx):
            target_owner = owner or session["username"]
            ctx["target"] = target_owner
            rows = []
            for fid, entry in sorted(self.metadata.all().items()):
                if entry["owner"] != target_owner:
                    continue
                if self._can(session, fid, entry, "read"):
                    rows.append(self._describe(fid, entry))
            return rows

        return self._run(session_id, "LIST_FILES", owner or "-", func)

    # ------------------------------------------------------ integrity and status

    def _check_file(self, fid, entry):
        owner, sha = entry["owner"], entry["sha256"]
        row = {"file_id": fid, "file_name": entry["file_name"], "owner": owner}
        try:
            lock = ResourceLock(file_lock_name(fid), str(os.getpid()), timeout=self.timeout, wait=0)
            with lock:
                _content, states, repaired = self.replicas.synchronize(owner, fid, sha)
        except ProxyError as exc:
            states, _contents = self.replicas.inspect(owner, fid, sha)
            status = "UNRECOVERABLE" if exc.code == STATUS_UNAVAILABLE else "BUSY"
            row.update({"replicas": states, "repaired": [], "status": status})
            return row
        if repaired:
            log_operation(SYSTEM_USER, "RECOVERY", fid, f"repaired: {', '.join(repaired)}")
        remaining = [s for s in states.values() if s not in ("ok", "repaired")]
        if remaining:
            status = "DEGRADED"
        elif repaired:
            status = "REPAIRED"
        else:
            status = "CONSISTENT"
        row.update({"replicas": states, "repaired": repaired, "status": status})
        return row

    def integrity_check(self):
        def func(session, ctx):
            ctx["target"] = "all"
            return [self._check_file(fid, entry)
                    for fid, entry in sorted(self.metadata.all().items())]

        return self._run(None, "INTEGRITY_CHECK", "all", func, system=True)

    def status(self):
        active = []
        for s in self.sessions.active():
            active.append({
                "session_id": str(s.get("session_id", "")),
                "client_id": s.get("client_id", "-"),
                "username": s.get("username", "-"),
                "login_time": s.get("login_time", "-"),
                "pid": s.get("pid", "-"),
            })
        servers = [{"name": s.name, "status": s.status(), "directory": s.directory}
                   for s in self.replicas.servers]
        files = []
        for fid, entry in sorted(self.metadata.all().items()):
            files.append({
                "file_name": entry["file_name"],
                "owner": entry["owner"],
                "locations": self.replicas.locations(entry["owner"], fid),
            })
        return {"active_clients": active, "storage_servers": servers, "files": files}

    def config(self):
        return {
            "storage_server_count": self.system_config["storage_server_count"],
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    # ----------------------------------------------------------- system commands

    def init_system(self):
        ensure_base_dirs()
        ensure_default_config()

    def cleanup_system(self):
        """Delete user data in servers/, clients/ and logs/. config/ is preserved."""
        for root in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(root):
                continue
            for name in os.listdir(root):
                path = os.path.join(root, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_base_dirs()
