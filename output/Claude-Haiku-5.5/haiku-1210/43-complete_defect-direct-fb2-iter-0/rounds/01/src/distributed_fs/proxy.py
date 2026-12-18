"""Proxy server: authentication, sessions, permissions, locking and routing
to the storage servers."""
import os
import shutil
from collections import Counter

from distributed_fs.access import (
    PermissionStore,
    authorize,
    is_allowed,
    normalize_permission,
)
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR
from distributed_fs.sessions import SessionStore
from distributed_fs.settings import (
    ensure_layout,
    load_system_config,
    load_users,
    validate_file_name,
)
from distributed_fs.storage import StorageManager


class Proxy:
    """The proxy server. All client requests go through this object."""

    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.users = load_users()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionStore(self.system_config["max_clients"], self.timeout)
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.permissions = PermissionStore(self.timeout)
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ #
    # Session and authentication
    # ------------------------------------------------------------------ #
    def get_session(self, session_id):
        record = self.sessions.get(session_id)
        if record is None:
            if not session_id:
                raise DFSError("Please login first.")
            raise DFSError("Session is invalid or expired. Please login again.")
        return record

    def login(self, username, password):
        username = str(username)
        if username not in self.users:
            log_operation("LOGIN_FAILED", user=username, result="FAILED: user not found")
            raise DFSError("User does not exist.")
        if self.users[username] != str(password):
            log_operation("LOGIN_FAILED", user=username, result="FAILED: wrong password")
            raise DFSError("Incorrect password.")
        try:
            record = self.sessions.add(username)
        except DFSError as exc:
            log_operation("LOGIN_FAILED", user=username, result=f"FAILED: {exc}")
            raise
        path = self.queue.enqueue(record["client_id"], username, "LOGIN_SUCCESS", username)
        self.queue.complete(path, "done")
        log_operation("LOGIN_SUCCESS", user=username, client=record["client_id"], result="OK")
        return record["session_id"]

    def logout(self, session_id):
        record = self.get_session(session_id)
        user = record["username"]
        cid = record["client_id"]
        path = self.queue.enqueue(cid, user, "LOGOUT", user)
        self.sessions.remove(session_id)
        self.queue.complete(path, "done")
        log_operation("LOGOUT", user=user, client=cid, result="OK")
        return "Logged out."

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _resolve_owner(self, user, file_name):
        """Current user's file first, then any other user's file of that name."""
        candidates = [user] + [u for u in sorted(self.users) if u != user]
        for owner in candidates:
            if self.storage.has_file(owner, file_name):
                return owner
        return None

    def _require_owner(self, user, file_name):
        owner = self._resolve_owner(user, file_name)
        if owner is None:
            raise DFSError("File not found.")
        return owner

    def _with_write_lock(self, identifier, func):
        lock = FileLock(f"write_{identifier}", self.timeout)
        if not lock.acquire(wait=0.0):
            raise DFSError(
                "File is being written by another process. Please retry later."
            )
        try:
            return func()
        finally:
            lock.release()

    def _run_op(self, record, event, target, func):
        """Run an operation, recording a queue file and an operation log entry."""
        user = record["username"]
        cid = record["client_id"]
        path = self.queue.enqueue(cid, user, event, target)
        try:
            result = func()
        except DFSError as exc:
            self.queue.complete(path, f"failed: {exc}")
            log_operation(event, user=user, client=cid, target=target,
                          result=f"FAILED: {exc}")
            raise
        self.queue.complete(path, "done")
        log_operation(event, user=user, client=cid, target=target, result="OK")
        return result

    # ------------------------------------------------------------------ #
    # File operations
    # ------------------------------------------------------------------ #
    def create_file(self, session_id, file_name, permission):
        record = self.get_session(session_id)
        user = record["username"]
        validate_file_name(file_name)
        perm = normalize_permission(permission)
        ident = f"{user}_{file_name}"

        def create():
            def do_create():
                if self.storage.has_file(user, file_name):
                    raise DFSError("File already exists.")
                self.storage.write_content(user, file_name, "")
                self.permissions.set(ident, perm)
            return self._with_write_lock(ident, do_create)

        self._run_op(record, "CREATE_FILE", file_name, create)
        log_operation("CREATE_FILE_PERMISSION", user=user, client=record["client_id"],
                      target=file_name, permission=perm, result="OK")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        record = self.get_session(session_id)
        user = record["username"]
        cid = record["client_id"]
        validate_file_name(file_name)

        def action():
            owner = self._require_owner(user, file_name)
            ident = f"{owner}_{file_name}"
            perm = self.permissions.get(ident)
            authorize(user, "read", owner, file_name, perm, cid)
            content, recovered = self.storage.read_content(owner, file_name)
            for server in recovered:
                log_operation("RECOVERY", user=user, client=cid, target=ident,
                              result="OK", detail=f"restored replica on {server}")
            return content

        return self._run_op(record, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        record = self.get_session(session_id)
        user = record["username"]
        cid = record["client_id"]
        validate_file_name(file_name)
        if not isinstance(content, str):
            raise DFSError("Content must be text.")
        if len(content.encode("utf-8")) > self.max_file_size:
            raise DFSError("File exceeds the 500KB size limit.")

        def action():
            owner = self._require_owner(user, file_name)
            ident = f"{owner}_{file_name}"
            perm = self.permissions.get(ident)
            authorize(user, "write", owner, file_name, perm, cid)
            self._with_write_lock(
                ident, lambda: self.storage.write_content(owner, file_name, content)
            )
            return "File written successfully."

        return self._run_op(record, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        record = self.get_session(session_id)
        user = record["username"]
        cid = record["client_id"]
        validate_file_name(file_name)

        def action():
            owner = self._require_owner(user, file_name)
            ident = f"{owner}_{file_name}"
            perm = self.permissions.get(ident)
            authorize(user, "delete", owner, file_name, perm, cid)

            def remove():
                if not self.storage.delete_content(owner, file_name):
                    raise DFSError("File not found.")
                self.permissions.remove(ident)
                return "File deleted successfully."

            return self._with_write_lock(ident, remove)

        return self._run_op(record, "DELETE_FILE", file_name, action)

    def search_files(self, session_id, keyword):
        record = self.get_session(session_id)
        user = record["username"]
        cid = record["client_id"]
        key = str(keyword or "").lower()
        if not key:
            raise DFSError("Please provide a keyword.")

        def action():
            results = []
            for owner, name in self.storage.list_files():
                if key not in name.lower():
                    continue
                ident = f"{owner}_{name}"
                perm = self.permissions.get(ident)
                if not is_allowed(user, "read", owner, perm):
                    continue
                locations = [
                    server for server, state in self.storage.distribution(owner, name).items()
                    if state == "ok"
                ]
                results.append({
                    "name": name,
                    "owner": owner,
                    "identifier": ident,
                    "permission": perm,
                    "locations": locations,
                })
            return results

        results = self._run_op(record, "SEARCH_FILES", keyword, action)
        log_operation("SEARCH_FILES_RESULT", user=user, client=cid, target=keyword,
                      result=f"OK: {len(results)} match(es)")
        return results

    def list_files(self, session_id, owner=None):
        record = self.get_session(session_id)
        user = record["username"]
        target = str(owner) if owner else user
        if target not in self.users:
            raise DFSError("User not found.")

        def action():
            rows = []
            for o, name in self.storage.list_files():
                if o != target:
                    continue
                ident = f"{o}_{name}"
                perm = self.permissions.get(ident)
                if not is_allowed(user, "read", o, perm):
                    continue
                size, mtime = self.storage.file_info(o, name)
                rows.append({
                    "name": name,
                    "owner": o,
                    "identifier": ident,
                    "permission": perm,
                    "size": size,
                    "modified": mtime,
                    "distribution": self.storage.distribution(o, name),
                })
            return rows

        return self._run_op(record, "LIST_FILES", target, action)

    # ------------------------------------------------------------------ #
    # Integrity, status and system management
    # ------------------------------------------------------------------ #
    def integrity_check(self):
        report = []
        for owner, name in self.storage.list_files():
            info = self.storage.integrity(owner, name)
            status = info["status"]
            if status == "DEGRADED":
                recovered = self.storage.recover(owner, name)
                if recovered:
                    info = self.storage.integrity(owner, name)
                    status = "RECOVERED"
                    for server in recovered:
                        log_operation("RECOVERY", user=owner, target=f"{owner}_{name}",
                                      result="OK", detail=f"restored replica on {server}")
            report.append({
                "identifier": f"{owner}_{name}",
                "owner": owner,
                "name": name,
                "replicas": info["replicas"],
                "status": status,
            })
        log_operation("INTEGRITY_CHECK", result=f"OK: {len(report)} file(s)")
        return report

    def system_status(self):
        active = self.sessions.active()
        records = self.storage.list_files()
        servers = {}
        for server in self.storage.servers:
            online = self.storage.is_online(server)
            files = 0
            if online:
                files = sum(
                    1 for o, n in records
                    if self.storage.distribution(o, n).get(server) == "ok"
                )
            servers[server] = {"status": "online" if online else "offline", "files": files}
        owners = Counter(o for o, _ in records)
        return {
            "clients": [
                {"client_id": r.get("client_id"), "username": r.get("username"),
                 "pid": r.get("pid")}
                for r in active
            ],
            "max_clients": self.system_config["max_clients"],
            "servers": servers,
            "owners": dict(owners),
            "total_files": len(records),
        }

    def get_config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_layout()
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_layout()
        log_operation("CLEANUP", result="OK")
        return "System cleaned up."
