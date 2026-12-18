"""Proxy server: authentication, permission checks, concurrency control,
cache coherence and coordination of the storage servers."""
import os
import re
import shutil
import uuid

from distributed_fs import paths, settings
from distributed_fs.errors import FSError
from distributed_fs.file_lock import run_locked
from distributed_fs.operation_log import log_operation
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.session_store import SessionStore
from distributed_fs.storage import (
    CONSISTENT,
    OK,
    ReplicaStore,
    checksum,
)

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"
SYSTEM_USER = "system"
BUSY_FILE_MESSAGE = "The file is being written by another process, please retry later."
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_file_name(file_name):
    if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")
    return file_name


def is_allowed(username, owner, level, operation):
    """Permission rules.

    full:     everyone may read, write and delete.
    writable: everyone may read and write; only the owner may delete.
    readonly: everyone may read; only the owner may write or delete.
    private:  only the owner may access.
    The owner always has full access.
    """
    if username == owner:
        return True
    if level == "private":
        return False
    if operation == "read":
        return level in ("full", "writable", "readonly")
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False


class Proxy:
    def __init__(self):
        settings.ensure_layout()
        self.system_config = settings.load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = ReplicaStore(self.timeout)
        self.sessions = SessionStore(self.timeout)

    # ----- helpers ----------------------------------------------------------
    def _require_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Please login first.")
        return session

    def _with_file_lock(self, file_id, fn, wait=0.0):
        return run_locked(f"file_{file_id}", self.timeout, fn, BUSY_FILE_MESSAGE, wait=wait)

    @staticmethod
    def _resolve(files, username, file_name):
        """Own file first; otherwise another user's file of the same name."""
        own = f"{username}_{file_name}"
        if own in files:
            return own
        matches = sorted(fid for fid, meta in files.items() if meta.get("file_name") == file_name)
        return matches[0] if matches else None

    def _check_access(self, ctx, files, file_id, operation, username):
        meta = files[file_id]
        level = self.storage.read_permissions().get(file_id, DEFAULT_PERMISSION)
        ctx["permission"] = level
        allowed = is_allowed(username, meta["owner"], level, operation)
        ctx["verification"] = "GRANTED" if allowed else "DENIED"
        if not allowed:
            ctx["result"] = "Permission denied."
            raise FSError("Permission denied.")

    def _run(self, session, operation, target, parameters, action):
        """Execute an operation through the operation queue and log it."""
        username = session["username"]
        ctx = {"permission": None, "verification": "N/A", "result": "OK"}
        request = OperationQueue.submit(session["clientId"], operation, target, parameters)
        try:
            value = action(ctx)
        except Exception as exc:
            if isinstance(exc, FSError):
                message = str(exc)
            else:
                message = f"Internal error: {exc}"
            request.finish(1, message)
            log_operation(username, operation, target, ctx["permission"], message, ctx["verification"])
            if isinstance(exc, FSError):
                raise
            raise FSError(message) from exc
        request.finish(0, ctx["result"])
        log_operation(username, operation, target, ctx["permission"], ctx["result"], ctx["verification"])
        return value

    def _invalidate_caches(self, file_name):
        """Remove stale copies of a file from every client cache."""
        if not os.path.isdir(paths.CLIENTS_DIR):
            return
        for entry in os.listdir(paths.CLIENTS_DIR):
            path = os.path.join(paths.CLIENTS_DIR, entry, "cache", file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    # ----- authentication and sessions -------------------------------------
    def login(self, client_id, username, password):
        users = settings.load_users()
        entry = users.get(username)
        if not isinstance(entry, dict):
            log_operation(username, "LOGIN_FAILED", None, None, "User does not exist.", "N/A")
            raise FSError("User does not exist.")
        if entry.get("password") != password:
            log_operation(username, "LOGIN_FAILED", None, None, "Incorrect password.", "N/A")
            raise FSError("Incorrect password.")
        session_id = SessionStore.new_session_id()
        try:
            self.sessions.register(session_id, client_id, username, self.max_clients)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", None, None, str(exc), "N/A")
            raise
        log_operation(username, "LOGIN_SUCCESS", None, None, "Login successful.", "N/A")
        return session_id

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", None, None, "Logged out.", "N/A")

    # ----- file operations --------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        username = session["username"]

        def action(ctx):
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            ctx["permission"] = permission
            file_id = f"{username}_{file_name}"

            def create_now():
                def mutate(files, perms):
                    if file_id in files:
                        raise FSError("File already exists.")
                    written = self.storage.write_replicas(username, file_id, b"")
                    if not written:
                        raise FSError("No storage server is available.")
                    now = settings.now_iso()
                    files[file_id] = {
                        "file_name": file_name,
                        "owner": username,
                        "created_at": now,
                        "modified_at": now,
                        "size": 0,
                        "checksum": checksum(b""),
                        "replicas": written,
                    }
                    perms[file_id] = permission
                self.storage.update_metadata(mutate)

            self._with_file_lock(file_id, create_now)
            ctx["result"] = "File created successfully."
            return ctx["result"]

        return self._run(session, "CREATE_FILE", file_name, {"permission": permission}, action)

    def _recover(self, file_id):
        meta = self.storage.read_index().get(file_id)
        if meta is None:
            raise FSError("File not found.")
        status, good, _ = self.storage.repair(meta["owner"], file_id, meta)
        if status != CONSISTENT:
            log_operation(SYSTEM_USER, "REPLICA_RECOVERY", file_id, None, status, "N/A")
        if good is None:
            raise FSError("No valid replica available.")
        return good

    def _read_content(self, file_id):
        meta = self.storage.read_index().get(file_id)
        if meta is None:
            raise FSError("File not found.")
        data, states = self.storage.inspect(meta["owner"], file_id, meta)
        if data is not None and all(state == OK for state in states.values()):
            return data.decode("utf-8", errors="replace")
        # Slow path: a replica is missing/corrupted or a write is in progress.
        good = self._with_file_lock(file_id, lambda: self._recover(file_id), wait=self.timeout)
        return good.decode("utf-8", errors="replace")

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        username = session["username"]

        def action(ctx):
            validate_file_name(file_name)
            files = self.storage.read_index()
            file_id = self._resolve(files, username, file_name)
            if file_id is None:
                raise FSError("File not found.")
            self._check_access(ctx, files, file_id, "read", username)
            content = self._read_content(file_id)
            ctx["result"] = "File read successfully."
            return content

        return self._run(session, "READ_FILE", file_name, {}, action)

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        username = session["username"]
        parameters = {"bytes": len(content.encode("utf-8"))}

        def action(ctx):
            validate_file_name(file_name)
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise FSError(f"File exceeds the maximum size of {self.max_file_size // 1024}KB.")
            files = self.storage.read_index()
            file_id = self._resolve(files, username, file_name)
            if file_id is None:
                raise FSError("File not found.")
            self._check_access(ctx, files, file_id, "write", username)

            def write_now():
                def mutate(current_files, perms):
                    meta = current_files.get(file_id)
                    if meta is None:
                        raise FSError("File not found.")
                    written = self.storage.write_replicas(meta["owner"], file_id, data)
                    if not written:
                        raise FSError("No storage server is available.")
                    meta.update({
                        "size": len(data),
                        "checksum": checksum(data),
                        "modified_at": settings.now_iso(),
                        "replicas": written,
                    })
                self.storage.update_metadata(mutate)

            self._with_file_lock(file_id, write_now)
            self._invalidate_caches(file_name)
            ctx["result"] = "File written successfully."
            return ctx["result"]

        return self._run(session, "WRITE_FILE", file_name, parameters, action)

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        username = session["username"]

        def action(ctx):
            validate_file_name(file_name)
            files = self.storage.read_index()
            file_id = self._resolve(files, username, file_name)
            if file_id is None:
                raise FSError("File not found.")
            self._check_access(ctx, files, file_id, "delete", username)

            def delete_now():
                def mutate(current_files, perms):
                    meta = current_files.pop(file_id, None)
                    if meta is None:
                        raise FSError("File not found.")
                    self.storage.remove_replicas(meta["owner"], file_id)
                    perms.pop(file_id, None)
                self.storage.update_metadata(mutate)

            self._with_file_lock(file_id, delete_now)
            self._invalidate_caches(file_name)
            ctx["result"] = "File deleted successfully."
            return ctx["result"]

        return self._run(session, "DELETE_FILE", file_name, {}, action)

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        username = session["username"]

        def action(ctx):
            files = self.storage.read_index()
            perms = self.storage.read_permissions()
            needle = keyword.lower()
            results = []
            for file_id in sorted(files):
                meta = files[file_id]
                if needle not in meta.get("file_name", "").lower():
                    continue
                level = perms.get(file_id, DEFAULT_PERMISSION)
                if not is_allowed(username, meta["owner"], level, "read"):
                    continue
                present = [
                    s for s in self.storage.servers
                    if os.path.isfile(self.storage.replica_path(s, meta["owner"], file_id))
                ]
                results.append({
                    "file_name": meta["file_name"],
                    "owner": meta["owner"],
                    "permission": level,
                    "servers": present,
                })
            ctx["result"] = f"{len(results)} match(es) found."
            return results

        return self._run(session, "SEARCH_FILE", keyword, {}, action)

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        username = session["username"]
        target_owner = owner or username

        def action(ctx):
            files = self.storage.read_index()
            perms = self.storage.read_permissions()
            results = []
            for file_id in sorted(files):
                meta = files[file_id]
                if meta.get("owner") != target_owner:
                    continue
                level = perms.get(file_id, DEFAULT_PERMISSION)
                if not is_allowed(username, target_owner, level, "read"):
                    continue
                _, states = self.storage.inspect(target_owner, file_id, meta)
                results.append({
                    "file_name": meta["file_name"],
                    "owner": target_owner,
                    "permission": level,
                    "size": meta.get("size", 0),
                    "distribution": states,
                })
            ctx["result"] = f"{len(results)} file(s) listed."
            return results

        return self._run(session, "LIST_FILES", target_owner, {}, action)

    # ----- system operations ------------------------------------------------
    def _check_one(self, file_id):
        meta = self.storage.read_index().get(file_id)
        if meta is None:
            return None
        status, _, states = self.storage.repair(meta["owner"], file_id, meta)
        if status != CONSISTENT:
            log_operation(SYSTEM_USER, "REPLICA_RECOVERY", file_id, None, status, "N/A")
        return {
            "file_id": file_id,
            "file_name": meta.get("file_name", file_id),
            "owner": meta.get("owner", "-"),
            "status": status,
            "replicas": states,
        }

    def integrity_check(self):
        report = []
        for file_id in sorted(self.storage.read_index()):
            try:
                entry = self._with_file_lock(
                    file_id, lambda fid=file_id: self._check_one(fid), wait=self.timeout
                )
            except FSError as exc:
                entry = {
                    "file_id": file_id,
                    "file_name": file_id,
                    "owner": "-",
                    "status": "BUSY",
                    "replicas": {},
                    "message": str(exc),
                }
            if entry is not None:
                report.append(entry)
        log_operation(SYSTEM_USER, "INTEGRITY_CHECK", None, None, f"{len(report)} file(s) checked", "N/A")
        return report

    def system_status(self):
        clients = [
            {
                "clientId": s.get("clientId"),
                "username": s.get("username"),
                "loginStatus": s.get("loginStatus"),
                "pid": s.get("pid"),
            }
            for s in self.sessions.list_sessions()
        ]
        files = self.storage.read_index()
        distribution = {}
        for file_id in sorted(files):
            owner = files[file_id].get("owner", "-")
            distribution[file_id] = [
                s for s in self.storage.servers
                if os.path.isfile(self.storage.replica_path(s, owner, file_id))
            ]
        return {
            "max_clients": self.max_clients,
            "clients": clients,
            "servers": self.storage.health(),
            "files": distribution,
        }

    def get_config(self):
        return dict(self.system_config)

    def init_system(self):
        settings.ensure_layout()
        return "System initialized."

    def cleanup_system(self):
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
        settings.ensure_layout()
        return "System cleaned up."
