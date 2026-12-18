"""Proxy server: authentication, permissions, locking, replication and caching coordination."""
import os
import shutil

from distributed_fs import paths
from distributed_fs.config_manager import (
    VALID_PERMISSIONS,
    ensure_default_configs,
    load_system_config,
    load_users,
)
from distributed_fs.errors import DFSError
from distributed_fs.locking import resource_lock
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import complete, enqueue
from distributed_fs.permissions import PermissionManager
from distributed_fs.session import SessionManager
from distributed_fs.storage import (
    OK,
    StorageCluster,
    make_fid,
    validate_file_name,
)

FILE_BUSY_MESSAGE = "File is being written by another process. Please retry later."


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass


class Proxy:
    def __init__(self):
        paths.ensure_base_dirs()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.storage = StorageCluster()
        self.sessions = SessionManager()
        self.permissions = PermissionManager()

    # ----- helpers -----
    def _session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise DFSError("Not logged in or session expired. Please login first.")
        return session

    def _resolve(self, user, name):
        owner = self.storage.find_owner(user, name)
        if owner is None:
            raise DFSError("File not found.")
        return owner

    def _run_write_op(self, session, operation, fid, action, details=""):
        """Run a mutating action under the file lock, with queue record and logging."""
        user = session["username"]
        qpath, entry = enqueue(session["client_id"], user, operation, fid)
        result = "FAILURE"
        try:
            with resource_lock(fid, wait=0.0, busy_message=FILE_BUSY_MESSAGE):
                action()
            result = "SUCCESS"
        except DFSError as exc:
            log_operation(user, operation, fid, "FAILURE", str(exc))
            raise
        finally:
            complete(qpath, entry, result)
        log_operation(user, operation, fid, "SUCCESS", details)

    # ----- authentication -----
    def login(self, username, password):
        """Authenticate and create a session. Returns the session id."""
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise DFSError("Invalid username or password.")
        max_clients = int(self.system_config.get("max_clients", 3))
        try:
            session_id = self.sessions.create(username, os.getpid(), max_clients)
        except DFSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client_id={os.getpid()}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ----- file operations -----
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        name = validate_file_name(file_name)
        if permission not in VALID_PERMISSIONS:
            log_operation(user, "CREATE_FILE", name, "FAILURE", "invalid permission")
            raise DFSError("Invalid permission. Use one of: full, writable, readonly, private.")
        fid = make_fid(user, name)

        def action():
            if self.storage.exists(user, name):
                raise DFSError("File already exists.")
            self.storage.write_replicas(user, name, b"")
            self.permissions.set_level(fid, permission)

        self._run_write_op(session, "CREATE_FILE", fid, action, f"permission={permission}")
        return fid

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        name = validate_file_name(file_name)
        owner = self._resolve(user, name)
        fid = make_fid(owner, name)
        self.permissions.check(user, owner, fid, "read")
        try:
            data = self.storage.read_verified(owner, name)
        except DFSError as exc:
            log_operation(user, "READ_FILE", fid, "FAILURE", str(exc))
            raise
        recovered = self.storage.recover(owner, name)
        if recovered:
            log_operation(user, "RECOVER_REPLICA", fid, "SUCCESS",
                          f"restored_on={','.join(recovered)}")
        log_operation(user, "READ_FILE", fid, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        name = validate_file_name(file_name)
        owner = self._resolve(user, name)
        fid = make_fid(owner, name)
        data = content.encode("utf-8")
        max_size = int(self.system_config.get("max_file_size", 500 * 1024))
        if len(data) > max_size:
            log_operation(user, "WRITE_FILE", fid, "FAILURE", "size limit exceeded")
            raise DFSError("File exceeds the maximum size of 500KB.")
        self.permissions.check(user, owner, fid, "write")
        self._run_write_op(session, "WRITE_FILE", fid,
                           lambda: self.storage.write_replicas(owner, name, data),
                           f"size={len(data)}")
        return fid

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        name = validate_file_name(file_name)
        owner = self._resolve(user, name)
        fid = make_fid(owner, name)
        self.permissions.check(user, owner, fid, "delete")

        def action():
            self.storage.delete_replicas(owner, name)
            self.permissions.remove(fid)

        self._run_write_op(session, "DELETE_FILE", fid, action)
        return fid

    def search(self, session_id, keyword):
        session = self._session(session_id)
        kw = (keyword or "").lower()
        results = [{"owner": o, "name": n}
                   for o, n in self.storage.list_files() if kw in n.lower()]
        log_operation(session["username"], "SEARCH", keyword, "SUCCESS",
                      f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        result = []
        for o, n in self.storage.list_files():
            if owner and o != owner:
                continue
            fid = make_fid(o, n)
            result.append({
                "owner": o,
                "name": n,
                "fid": fid,
                "permission": self.permissions.get_level(fid),
                "replicas": self.storage.check_file(o, n),
            })
        log_operation(session["username"], "LIST_FILES", owner or "-", "SUCCESS",
                      f"count={len(result)}")
        return result

    # ----- maintenance and status -----
    def integrity_check(self):
        reports = []
        for o, n in self.storage.list_files():
            before = self.storage.check_file(o, n)
            if any(state != OK for state in before.values()):
                self.storage.recover(o, n)
            after = self.storage.check_file(o, n)
            if all(state == OK for state in after.values()):
                status = "CONSISTENT" if all(s == OK for s in before.values()) else "RECOVERED"
            else:
                status = "DEGRADED"
            reports.append({"owner": o, "name": n, "fid": make_fid(o, n),
                            "replicas": after, "status": status})
        log_operation("-", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(reports)}")
        return reports

    def status(self):
        return {
            "active_clients": self.sessions.list_active(),
            "servers": self.storage.health_status(),
            "distribution": self.storage.distribution(),
        }

    def config_info(self):
        cfg = dict(self.system_config)
        cfg["storage_server_count"] = len(paths.SERVER_NAMES)
        return cfg

    def init_system(self):
        paths.ensure_base_dirs()
        ensure_default_configs()

    def cleanup_system(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(directory)
        paths.ensure_base_dirs()
        ensure_default_configs()
