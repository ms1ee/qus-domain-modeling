"""Proxy server: coordinates sessions, permissions, replicated storage,
locking, operation queues, caching metadata, and logging."""
import hashlib
import os
import shutil

from distributed_fs.config import (
    DEFAULT_PERMISSIONS,
    ensure_default_configs,
    load_system_config,
    load_users,
    read_bytes,
    read_json,
    update_json,
)
from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.oplog import log_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSIONS_FILE,
    PERMISSIONS_LOCK_FILE,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_base_dirs,
)
from distributed_fs.permissions import DEFAULT_PERMISSION, PERMISSION_LEVELS, check_permission
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager

BUSY_MESSAGE = "File is being written by another process, please retry later."
LOCK_WAIT_SECONDS = 1.0
SYSTEM_USER = "system"
MAX_NAME_LENGTH = 200


def validate_file_name(name):
    if (
        not name
        or name in (".", "..")
        or name.startswith(".")
        or "/" in name
        or "\\" in name
        or len(name) > MAX_NAME_LENGTH
    ):
        raise DFSError("Invalid file name.")


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_default_configs()
        cfg = load_system_config()
        self.system_config = {
            "storage_servers": list(cfg["storage_servers"]),
            "max_clients": int(cfg["max_clients"]),
            "cache_size": int(cfg["cache_size"]),
            "operation_timeout_seconds": int(cfg["operation_timeout_seconds"]),
            "max_file_size_bytes": int(cfg["max_file_size_bytes"]),
        }
        self.operation_timeout = self.system_config["operation_timeout_seconds"]
        self.max_file_size = self.system_config["max_file_size_bytes"]
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ helpers
    def _user(self, session_id):
        return self.sessions.get(session_id)["username"]

    def _permission_of(self, identifier):
        permissions = read_json(PERMISSIONS_FILE, DEFAULT_PERMISSIONS)
        if not isinstance(permissions, dict):
            return DEFAULT_PERMISSION
        return permissions.get(identifier, DEFAULT_PERMISSION)

    def _resolve_owner(self, user, file_name):
        validate_file_name(file_name)
        owner = self.storage.find_owner(file_name, user)
        if owner is None:
            raise DFSError("File not found.")
        return owner

    def _lock_path(self, identifier):
        return os.path.join(TEMP_DIR, f"{identifier}.lock")

    def _run_exclusive(self, identifier, user, op_type, level, action):
        """Run a modifying action under the file lock, tracked by the operation queue."""
        entry_id = self.queue.enqueue(identifier, user, op_type)
        try:
            with FileLock(
                self._lock_path(identifier),
                timeout=self.operation_timeout,
                wait=LOCK_WAIT_SECONDS,
                busy_message=BUSY_MESSAGE,
            ):
                self.queue.update_status(identifier, entry_id, "running")
                result = action()
        except DFSError as exc:
            self.queue.update_status(identifier, entry_id, "failed")
            log_operation(
                user,
                op_type,
                target=identifier,
                permission=level,
                verification="GRANTED",
                result=f"FAILED: {exc}",
            )
            raise
        self.queue.update_status(identifier, entry_id, "completed")
        log_operation(
            user,
            op_type,
            target=identifier,
            permission=level,
            verification="GRANTED",
            result="SUCCESS",
        )
        return result

    # ------------------------------------------------------------ session api
    def login(self, username, password, client_id):
        users = load_users()
        stored = users.get(username) if username else None
        if not isinstance(stored, str) or stored != password:
            log_operation(username or "-", "LOGIN_FAILED", result="FAILED")
            raise DFSError("Invalid username or password.")
        try:
            session_id = self.sessions.login(username, client_id, os.getpid())
        except DFSError as exc:
            log_operation(username, "LOGIN_REJECTED", result=f"FAILED: {exc}")
            raise
        log_operation(username, "LOGIN_SUCCESS", result="SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        self.sessions.logout(session_id)
        log_operation(session["username"], "LOGOUT", result="SUCCESS")

    # ------------------------------------------------------------- file api
    def create_file(self, session_id, file_name, permission):
        user = self._user(session_id)
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise DFSError("Invalid permission. Use one of: full, writable, readonly, private.")
        identifier = f"{user}_{file_name}"

        def action():
            if self.storage.existing_replicas(user, identifier):
                raise DFSError("File already exists.")
            written = self.storage.write_replicas(user, identifier, b"")
            if not written:
                raise DFSError("No storage server is available.")
            update_json(
                PERMISSIONS_FILE,
                PERMISSIONS_LOCK_FILE,
                DEFAULT_PERMISSIONS,
                lambda d: d.__setitem__(identifier, permission),
            )
            return identifier

        return self._run_exclusive(identifier, user, "CREATE_FILE", permission, action)

    def read_file(self, session_id, file_name):
        user = self._user(session_id)
        owner = self._resolve_owner(user, file_name)
        identifier = f"{owner}_{file_name}"
        level = self._permission_of(identifier)
        check_permission(user, owner, level, "READ", identifier)
        content, recovered = self.storage.read_with_recovery(owner, identifier)
        for server in recovered:
            log_operation(SYSTEM_USER, "RECOVERY", target=identifier, result=f"RESTORED_ON_{server}")
        log_operation(user, "READ_FILE", target=identifier, permission=level,
                      verification="GRANTED", result="SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        user = self._user(session_id)
        owner = self._resolve_owner(user, file_name)
        identifier = f"{owner}_{file_name}"
        level = self._permission_of(identifier)
        check_permission(user, owner, level, "WRITE", identifier)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise DFSError("File exceeds the 500KB size limit.")

        def action():
            if not self.storage.existing_replicas(owner, identifier):
                raise DFSError("File not found.")
            written = self.storage.write_replicas(owner, identifier, data)
            if not written:
                raise DFSError("No storage server is available.")
            return written

        self._run_exclusive(identifier, user, "WRITE_FILE", level, action)
        return len(data)

    def delete_file(self, session_id, file_name):
        user = self._user(session_id)
        owner = self._resolve_owner(user, file_name)
        identifier = f"{owner}_{file_name}"
        level = self._permission_of(identifier)
        check_permission(user, owner, level, "DELETE", identifier)

        def action():
            removed = self.storage.delete_replicas(owner, identifier)
            if removed == 0:
                raise DFSError("File not found.")
            update_json(
                PERMISSIONS_FILE,
                PERMISSIONS_LOCK_FILE,
                DEFAULT_PERMISSIONS,
                lambda d: d.pop(identifier, None),
            )
            return removed

        self._run_exclusive(identifier, user, "DELETE_FILE", level, action)

    def search_files(self, session_id, keyword):
        user = self._user(session_id)
        needle = keyword.lower()
        results = []
        for identifier, info in sorted(self.storage.scan().items()):
            if needle not in info["name"].lower():
                continue
            level = self._permission_of(identifier)
            if not check_permission_quiet(user, info["owner"], level, "READ"):
                continue
            results.append({
                "identifier": identifier,
                "name": info["name"],
                "owner": info["owner"],
                "permission": level,
                "replicas": [s for s in self.storage.servers if s in info["replicas"]],
            })
        log_operation(user, "SEARCH_FILES", target=keyword, result=f"{len(results)} match(es)")
        return results

    def list_files(self, session_id, target_user=None):
        user = self._user(session_id)
        target = target_user or user
        files = []
        for identifier, info in sorted(self.storage.scan().items()):
            if info["owner"] != target:
                continue
            level = self._permission_of(identifier)
            if not check_permission_quiet(user, target, level, "READ"):
                continue
            files.append({
                "identifier": identifier,
                "name": info["name"],
                "owner": target,
                "permission": level,
                "replicas": [s for s in self.storage.servers if s in info["replicas"]],
            })
        log_operation(user, "LIST_FILES", target=target, result=f"{len(files)} file(s)")
        return files

    # ---------------------------------------------------------- system api
    def integrity_report(self):
        report = []
        for identifier, info in sorted(self.storage.scan().items()):
            replicas = {}
            digests = {}
            for server in self.storage.servers:
                path = info["replicas"].get(server)
                data = read_bytes(path) if path else None
                if data is None:
                    replicas[server] = "MISSING"
                    continue
                try:
                    data.decode("utf-8")
                except UnicodeDecodeError:
                    replicas[server] = "CORRUPT"
                    continue
                if len(data) > self.max_file_size:
                    replicas[server] = "CORRUPT"
                    continue
                replicas[server] = "OK"
                digests[server] = hashlib.sha256(data).hexdigest()

            if "CORRUPT" in replicas.values():
                status = "CORRUPT"
            elif len(set(digests.values())) > 1:
                status = "INCONSISTENT"
            elif "MISSING" in replicas.values():
                status = "DEGRADED"
            else:
                status = "CONSISTENT"
            report.append({
                "identifier": identifier,
                "owner": info["owner"],
                "replicas": replicas,
                "status": status,
            })
        log_operation(SYSTEM_USER, "INTEGRITY_CHECK", result=f"{len(report)} file(s) checked")
        return report

    def status(self):
        active = self.sessions.active_sessions()
        distribution = {s: 0 for s in self.storage.servers}
        scan = self.storage.scan()
        for info in scan.values():
            for server in info["replicas"]:
                distribution[server] += 1
        return {
            "active_sessions": sorted(active.values(), key=lambda s: s.get("login_time", "")),
            "max_clients": self.system_config["max_clients"],
            "servers": self.storage.server_status(),
            "distribution": distribution,
            "total_files": len(scan),
        }

    def initialize(self):
        ensure_base_dirs()
        ensure_default_configs()
        log_operation(SYSTEM_USER, "SYSTEM_INIT", result="SUCCESS")

    def cleanup(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_base_dirs()
        log_operation(SYSTEM_USER, "SYSTEM_CLEANUP", result="SUCCESS")


def check_permission_quiet(user, owner, level, action):
    """Permission test used for listings; does not raise or log per entry."""
    from distributed_fs.permissions import is_allowed

    return is_allowed(user, owner, level, action)
