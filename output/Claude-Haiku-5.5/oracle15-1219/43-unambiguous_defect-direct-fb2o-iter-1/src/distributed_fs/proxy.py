"""Proxy server: the only component that touches storage servers and config.

Clients call the proxy with a session ID. Errors are reported with FSError.
"""
import os
import shutil
import time

from distributed_fs import opqueue, permissions, session, storage
from distributed_fs.auth import authenticate, user_exists
from distributed_fs.config import ensure_default_configs, load_system_config
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import write_json
from distributed_fs.locking import file_lock
from distributed_fs.logger import log_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    FILE_INDEX_FILE,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SERVERS_DIR,
    ensure_directories,
)

BUSY_MESSAGE = "File is being written by another process. Please retry later."
MAX_NAME_LENGTH = 128
INVALID_NAME_CHARS = set('/\\:*?"<>|')


def validate_name(name):
    if not name or len(name) > MAX_NAME_LENGTH or name.startswith("."):
        raise FSError("Invalid file name.")
    for ch in name:
        if ch in INVALID_NAME_CHARS or ch.isspace() or ord(ch) < 32:
            raise FSError("Invalid file name.")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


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
        ensure_directories()
        ensure_default_configs()
        self.system_config = load_system_config()
        self.servers = list(SERVER_NAMES)
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.operation_timeout = float(self.system_config["operation_timeout"])

    # ------------------------------------------------------------ helpers

    def _session(self, session_id):
        sess = session.get(session_id)
        if sess is None:
            raise FSError("Not logged in. Please login first.")
        return sess

    def _resolve_or_fail(self, username, file_name):
        found = storage.resolve(username, file_name)
        if found is None:
            raise FSError("File not found.")
        return found

    def _level(self, fid):
        return permissions.get_permission(fid)

    def _guarded(self, sess, operation, target, action):
        """Run a mutating operation with a queue record and failure logging."""
        request = opqueue.enqueue(sess["client_id"], sess["username"], operation, target)
        try:
            result = action()
        except FSError as exc:
            opqueue.complete(request, "failed")
            log_operation(sess["username"], operation, target, "FAILED", str(exc))
            raise
        opqueue.complete(request, "completed")
        return result

    # ------------------------------------------------------ user sessions

    def login(self, username, password, client_id=None):
        pid = int(client_id) if client_id is not None else os.getpid()
        if not authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        session_id = session.register(username, pid, self.max_clients)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                      f"client={pid} session={session_id}")
        return session_id

    def logout(self, session_id):
        sess = self._session(session_id)
        session.unregister(session_id)
        log_operation(sess["username"], "LOGOUT", "-", "SUCCESS", f"client={sess['client_id']}")
        return "Logged out."

    # ---------------------------------------------------------- file ops

    def create_file(self, session_id, file_name, permission="private"):
        sess = self._session(session_id)
        user = sess["username"]
        validate_name(file_name)
        permission = (permission or "private").strip().lower()
        if permission not in permissions.LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        fid = storage.file_id(user, file_name)

        def action():
            with file_lock(f"file_{fid}", busy_message=BUSY_MESSAGE):
                if storage.get_entry(fid) is not None:
                    raise FSError("File already exists.")
                written = storage.write_copies(user, file_name, "", self.servers)
                now = _now()
                storage.add_entry(fid, {
                    "name": file_name,
                    "owner": user,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": storage.sha256_text(""),
                    "replicas": list(self.servers),
                })
                permissions.set_permission(fid, permission)
            log_operation(user, "CREATE_FILE", file_name, "SUCCESS",
                          f"permission={permission} replicas={','.join(written)}")
            return "File created successfully."

        return self._guarded(sess, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]
        try:
            fid, entry = self._resolve_or_fail(user, file_name)
            permissions.check_access(user, entry["owner"], fid, self._level(fid), "read")
            content = storage.read_valid_copy(fid, entry)
        except FSError as exc:
            log_operation(user, "READ_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(user, "READ_FILE", file_name, "SUCCESS",
                      f"owner={entry['owner']} size={len(content)}")
        return content

    def write_file(self, session_id, file_name, content):
        sess = self._session(session_id)
        user = sess["username"]
        content = "" if content is None else content
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError(f"File exceeds the maximum size of {self.max_file_size // 1024}KB.")

        def action():
            fid, entry = self._resolve_or_fail(user, file_name)
            permissions.check_access(user, entry["owner"], fid, self._level(fid), "write")
            with file_lock(f"file_{fid}", busy_message=BUSY_MESSAGE):
                written = storage.write_copies(entry["owner"], entry["name"], content,
                                               entry["replicas"])
                storage.update_entry(fid, {
                    "checksum": storage.sha256_text(content),
                    "size": size,
                    "modified": _now(),
                })
            detail = f"size={size} servers={','.join(written)}"
            if len(written) < len(entry["replicas"]):
                detail += " degraded=true"
            log_operation(user, "WRITE_FILE", file_name, "SUCCESS", detail)
            return "File written successfully."

        return self._guarded(sess, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]

        def action():
            fid, entry = self._resolve_or_fail(user, file_name)
            permissions.check_access(user, entry["owner"], fid, self._level(fid), "delete")
            with file_lock(f"file_{fid}", busy_message=BUSY_MESSAGE):
                storage.remove_copies(entry["owner"], entry["name"], entry["replicas"])
                storage.remove_entry(fid)
                permissions.remove_permission(fid)
            log_operation(user, "DELETE_FILE", file_name, "SUCCESS", f"owner={entry['owner']}")
            return "File deleted successfully."

        return self._guarded(sess, "DELETE_FILE", file_name, action)

    def file_info(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]
        fid, entry = self._resolve_or_fail(user, file_name)
        level = self._level(fid)
        permissions.check_access(user, entry["owner"], fid, level, "read")
        return {
            "name": entry["name"],
            "owner": entry["owner"],
            "permission": level,
            "size": entry.get("size", 0),
            "created": entry.get("created", "-"),
            "modified": entry.get("modified", "-"),
            "replicas": {
                s: storage.replica_state(s, entry["owner"], entry["name"], entry["checksum"])
                for s in entry["replicas"]
            },
        }

    def search(self, session_id, keyword):
        sess = self._session(session_id)
        user = sess["username"]
        needle = keyword.lower()
        results = []
        index = storage.load_index()
        for fid in sorted(index):
            entry = index[fid]
            if needle not in entry["name"].lower():
                continue
            level = self._level(fid)
            if not permissions.is_allowed(user, entry["owner"], level, "read"):
                continue
            locations = [s for s in entry["replicas"]
                         if storage.replica_exists(s, entry["owner"], entry["name"])]
            results.append({
                "name": entry["name"],
                "owner": entry["owner"],
                "permission": level,
                "servers": locations,
            })
        log_operation(user, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, target_user=None):
        sess = self._session(session_id)
        user = sess["username"]
        target = target_user or user
        if target != user and not user_exists(target):
            raise FSError(f"Unknown user: {target}")
        results = []
        index = storage.load_index()
        for fid in sorted(index):
            entry = index[fid]
            if entry["owner"] != target:
                continue
            level = self._level(fid)
            if not permissions.is_allowed(user, target, level, "read"):
                continue
            states = {
                s: storage.replica_state(s, entry["owner"], entry["name"], entry["checksum"])
                for s in entry["replicas"]
            }
            results.append({
                "name": entry["name"],
                "owner": entry["owner"],
                "permission": level,
                "size": entry.get("size", 0),
                "replicas": states,
            })
        log_operation(user, "LIST_FILES", target, "SUCCESS", f"count={len(results)}")
        return results

    # ------------------------------------------------- system operations

    def integrity_check(self):
        reports = []
        index = storage.load_index()
        for fid in sorted(index):
            entry = index[fid]
            lock = file_lock(f"file_{fid}")
            if not lock.acquire():
                reports.append({
                    "file_id": fid, "name": entry["name"], "owner": entry["owner"],
                    "status": "busy", "replicas": {}, "repaired": [],
                })
                continue
            try:
                reports.append(storage.integrity_report(fid, entry))
            finally:
                lock.release()
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(reports)}")
        return reports

    def system_status(self):
        clients = [
            {"client_id": s["client_id"], "username": s["username"],
             "login_time": s.get("login_time", "-")}
            for s in session.list_active()
        ]
        index = storage.load_index()
        servers = {}
        for server in self.servers:
            available = storage.server_available(server)
            stored = 0
            if available:
                stored = sum(1 for e in index.values()
                             if storage.replica_exists(server, e["owner"], e["name"]))
            servers[server] = {"available": available, "files": stored}
        distribution = []
        for fid in sorted(index):
            entry = index[fid]
            present = [s for s in entry["replicas"]
                       if storage.replica_exists(s, entry["owner"], entry["name"])]
            distribution.append({"file_id": fid, "name": entry["name"],
                                 "owner": entry["owner"], "servers": present})
        return {
            "clients": clients,
            "max_clients": self.max_clients,
            "servers": servers,
            "files": distribution,
        }

    def config_info(self):
        return {
            "storage_servers": len(self.servers),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
            "max_file_size_kb": self.max_file_size // 1024,
        }

    def init_system(self):
        ensure_directories()
        ensure_default_configs()
        log_operation("system", "INIT", "-", "SUCCESS", "directories and configuration ready")
        return "System initialized."

    def cleanup_system(self):
        """Delete user data: contents of servers/, clients/ and logs/.

        Configuration files in config/ are preserved; only the runtime file index
        and permission table (which describe the deleted user data) are reset.
        """
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_directories()
        write_json(FILE_INDEX_FILE, {})
        write_json(PERMISSIONS_FILE, {})
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
        return "System cleaned up."
