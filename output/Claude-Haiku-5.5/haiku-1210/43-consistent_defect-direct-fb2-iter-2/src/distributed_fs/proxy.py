"""Proxy server: sessions, permissions, locking, and file operations."""
import os

from .access import can_access, check_access, get_permission
from .common import FSError, remove_path, validate_file_name
from .locks import FileLock
from .logger import log_event
from .opqueue import complete_operation, enqueue_operation
from .paths import CLIENTS_DIR, LOGS_DIR, TEMP_DIR, ensure_dirs
from .session import SessionManager
from .settings import (
    ensure_default_config,
    load_permissions,
    load_system_config,
    load_users,
    normalize_permission,
    update_permissions,
)
from .storage import Storage

BUSY_MESSAGE = "File is being written by another process, please retry later."


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        remove_path(os.path.join(path, entry))


class Proxy:
    def __init__(self):
        ensure_default_config()
        self.system_config = load_system_config()
        ensure_dirs(self.system_config["servers"])
        self.storage = Storage(self.system_config["servers"])
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ----- helpers ----------------------------------------------------------
    def _require_session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    def _all_owners(self):
        return set(load_users()) | self.storage.owner_dirs()

    def _resolve_owner(self, username, name):
        """Own file first, then other users' files."""
        candidates = [username] + sorted(o for o in self._all_owners() if o != username)
        owner = self.storage.find_owner(name, candidates)
        if owner is None:
            raise FSError("File not found.")
        return owner

    def _run_locked(self, username, client_id, operation, file_id, exclusive, func, permission=None):
        """Run a file operation under a per-file lock with queue bookkeeping."""
        if permission is None:
            permission = get_permission(file_id)
        entry = enqueue_operation(file_id, client_id, operation)
        lock = FileLock(
            os.path.join(TEMP_DIR, f"{file_id}.lock"),
            shared=not exclusive,
            timeout=0.0,
            stale_after=self.operation_timeout,
        )
        if not lock.acquire():
            complete_operation(file_id, entry, "rejected")
            log_event(username, operation, file_id, "BUSY", permission=permission,
                      detail="locked by another process")
            raise FSError(BUSY_MESSAGE)
        try:
            result = func()
        except FSError as exc:
            complete_operation(file_id, entry, "failed")
            log_event(username, operation, file_id, "FAILED", permission=permission, detail=str(exc))
            raise
        finally:
            lock.release()
        complete_operation(file_id, entry, "done")
        log_event(username, operation, file_id, "SUCCESS", permission=permission)
        return result

    # ----- session management ----------------------------------------------
    def login(self, username, password):
        return self.sessions.login(username, password)

    def logout(self, session_id):
        session = self.sessions.logout(session_id)
        if session is None:
            return False
        log_event(session.get("username"), "LOGOUT", None, "SUCCESS", detail=session.get("client_id"))
        return True

    # ----- file operations --------------------------------------------------
    def create_file(self, session_id, file_name, permission="private"):
        session = self._require_session(session_id)
        user = session["username"]
        name = validate_file_name(file_name)
        perm = normalize_permission(permission)
        file_id = f"{user}_{name}"

        def func():
            if self.storage.file_exists(user, name):
                raise FSError("File already exists.")
            self.storage.write_content(user, name, "")

            def assign(data):
                data[file_id] = perm

            update_permissions(assign)
            return "File created successfully."

        return self._run_locked(user, session["client_id"], "CREATE_FILE", file_id, True, func,
                                permission=perm)

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        name = validate_file_name(file_name)
        owner = self._resolve_owner(user, name)
        file_id = f"{owner}_{name}"
        if not check_access(user, owner, name, "read", file_id):
            raise FSError("Permission denied.")

        def func():
            content, repaired = self.storage.read_content(owner, name)
            if repaired:
                log_event(user, "RECOVER_REPLICA", file_id, "SUCCESS",
                          detail="repaired=" + ",".join(repaired))
            return content

        return self._run_locked(user, session["client_id"], "READ_FILE", file_id, False, func)

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        name = validate_file_name(file_name)
        if not isinstance(content, str):
            content = str(content)
        if len(content.encode("utf-8")) > self.max_file_size:
            raise FSError("File exceeds the maximum size limit.")
        owner = self._resolve_owner(user, name)
        file_id = f"{owner}_{name}"
        if not check_access(user, owner, name, "write", file_id):
            raise FSError("Permission denied.")

        def func():
            self.storage.write_content(owner, name, content)
            return "File written successfully."

        return self._run_locked(user, session["client_id"], "WRITE_FILE", file_id, True, func)

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        name = validate_file_name(file_name)
        owner = self._resolve_owner(user, name)
        file_id = f"{owner}_{name}"
        if not check_access(user, owner, name, "delete", file_id):
            raise FSError("Permission denied.")

        def func():
            self.storage.delete_replicas(owner, name)

            def drop(data):
                data.pop(file_id, None)

            update_permissions(drop)
            return "File deleted successfully."

        return self._run_locked(user, session["client_id"], "DELETE_FILE", file_id, True, func)

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        target = owner or session["username"]
        permissions = load_permissions()
        result = []
        for (o, n), info in sorted(self.storage.list_files_all().items()):
            if o != target:
                continue
            file_id = f"{o}_{n}"
            result.append({
                "owner": o,
                "name": n,
                "permission": get_permission(file_id, permissions),
                "size": info["size"],
                "replicas": list(info["servers"]),
            })
        return result

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        needle = str(keyword).strip().lower()
        permissions = load_permissions()
        results = []
        for (owner, name), info in sorted(self.storage.list_files_all().items()):
            if needle not in name.lower():
                continue
            file_id = f"{owner}_{name}"
            permission = get_permission(file_id, permissions)
            if not can_access(user, owner, permission, "read"):
                continue
            results.append({
                "owner": owner,
                "name": name,
                "permission": permission,
                "replicas": list(info["servers"]),
            })
        return results

    def integrity_check(self, session_id):
        self._require_session(session_id)
        return [self.storage.check_integrity(o, n)
                for (o, n) in sorted(self.storage.list_files_all())]

    # ----- system management ------------------------------------------------
    def system_status(self):
        active = self.sessions.active_sessions()
        files = self.storage.list_files_all()
        return {
            "active_sessions": len(active),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.server_status(),
            "distribution": {f"{o}_{n}": list(info["servers"])
                             for (o, n), info in sorted(files.items())},
        }

    def config_info(self):
        return {
            "storage_servers": len(self.storage.server_names),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }

    def initialize(self):
        ensure_default_config()
        ensure_dirs(self.system_config["servers"])

    def cleanup(self):
        self.storage.clear_servers()
        _clear_directory(CLIENTS_DIR)
        _clear_directory(LOGS_DIR)
        ensure_dirs(self.system_config["servers"])
