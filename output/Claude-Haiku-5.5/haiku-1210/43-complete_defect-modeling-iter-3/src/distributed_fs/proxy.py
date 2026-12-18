"""Proxy server: authenticates sessions, enforces permissions and manages replicas."""

import os
import re
import time

from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    ensure_dirs,
    now_iso,
    remove_tree_contents,
)
from distributed_fs.protocol import submit_request, write_response
from distributed_fs.sessions import SessionStore
from distributed_fs.settings import (
    DEFAULT_PERMISSION,
    MAX_FILE_BYTES,
    PERMISSION_LEVELS,
    ensure_default_config,
    load_system_config,
    load_users,
)
from distributed_fs.storage import (
    StorageCluster,
    make_file_id,
    read_index,
    read_permissions,
    sha256_text,
    update_index,
    update_permission,
)

BUSY_MESSAGE = "File is being written by another process, please retry later."
READ_RETRIES = 3
_NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")

# Levels that grant each operation to users who do not own the file.
# The owner always has full rights.
ACCESS_RULES = {
    "read": ("full", "writable", "readonly"),
    "write": ("full", "writable"),
    "delete": ("full",),
}


def validate_file_name(file_name):
    if not isinstance(file_name, str) or not _NAME_RE.fullmatch(file_name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")


class Proxy:
    """Server-side component that every client operation goes through."""

    def __init__(self):
        ensure_dirs()
        ensure_default_config()
        self.system_config = load_system_config()
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionStore(self.system_config["max_clients"])

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        users = load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username or "-", "LOGIN_FAILED", "-", result="FAILURE", verification="FAIL")
            raise FSError("Login failed: invalid username or password.", 401)
        session_id = self.sessions.create(username, client_id, os.getpid())
        log_operation(username, "LOGIN_SUCCESS", "-", result="SUCCESS")
        return session_id

    def logout(self, session_id):
        record = self._require_session(session_id)
        self.sessions.remove(session_id)
        log_operation(record["username"], "LOGOUT", "-", result="SUCCESS")

    def _require_session(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            raise FSError("Not logged in. Please login first.", 401)
        return record

    def _execute(self, session_id, operation, target, parameters, func):
        """Queue the request in temp/, run func(username) and record the response."""
        record = self._require_session(session_id)
        username = record["username"]
        request_path = submit_request(record["client_id"], username, operation, target, parameters)
        try:
            result = func(username)
        except FSError as err:
            write_response(request_path, err.status_code, err.message)
            raise
        write_response(request_path, 200, "OK")
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _resolve(self, username, file_name):
        """Find the user's own file first, otherwise another user's file of that name."""
        index = read_index()
        own = index.get(make_file_id(username, file_name))
        if own is not None:
            return own
        others = sorted(
            (entry for entry in index.values() if entry.get("file_name") == file_name),
            key=lambda entry: entry["file_id"],
        )
        return others[0] if others else None

    @staticmethod
    def _is_allowed(username, entry, level, operation):
        if entry.get("owner") == username:
            return True
        return level in ACCESS_RULES[operation]

    def _authorize(self, username, entry, operation, requested):
        """Verify permission, record the verification in the log and return the level."""
        level = read_permissions().get(entry["file_id"], DEFAULT_PERMISSION)
        allowed = self._is_allowed(username, entry, level, operation)
        log_operation(
            username, "PERMISSION_CHECK", entry["file_id"], level,
            "PASS" if allowed else "FAIL",
            "SUCCESS" if allowed else "DENIED",
            detail="requested={}".format(requested),
        )
        if not allowed:
            raise FSError("Permission denied.", 403)
        return level

    def _replicate(self, owner, file_id, content):
        written = []
        for server in self.storage.server_names:
            if self.storage.write_replica(server, owner, file_id, content):
                written.append(server)
        return written

    def _probe(self, entry):
        """Inspect every replica. Returns (states, good_content_or_None)."""
        states = {}
        good = None
        for server in self.storage.server_names:
            state, text = self.storage.inspect_replica(
                server, entry["owner"], entry["file_id"], entry["checksum"])
            states[server] = state
            if state == "OK" and good is None:
                good = text
        return states, good

    @staticmethod
    def _needs_repair(states):
        return any(state in ("MISSING", "CORRUPT") for state in states.values())

    def _recover(self, entry):
        """Rewrite missing or corrupt replicas from a valid copy. Returns repaired servers."""
        lock = FileLock("file_{}".format(entry["file_id"]))
        if not lock.acquire(wait=0.0, owner="recovery"):
            return []
        try:
            if entry["file_id"] not in read_index():
                return []
            states, good = self._probe(entry)
            if good is None:
                return []
            repaired = []
            for server, state in list(states.items()):
                if state in ("MISSING", "CORRUPT") and self.storage.write_replica(
                        server, entry["owner"], entry["file_id"], good):
                    repaired.append(server)
                    states[server] = "OK"
            if repaired:
                present = [s for s in self.storage.server_names if states[s] == "OK"]

                def apply(index):
                    current = index.get(entry["file_id"])
                    if current is not None:
                        current["locations"] = present

                update_index(apply)
                for server in repaired:
                    log_operation("system", "RECOVER_REPLICA", entry["file_id"],
                                  result="SUCCESS", detail="server={}".format(server))
            return repaired
        finally:
            lock.release()

    def _read_valid_copy(self, entry):
        current = entry
        for _ in range(READ_RETRIES):
            states, good = self._probe(current)
            if good is not None:
                if self._needs_repair(states):
                    self._recover(current)
                return good
            time.sleep(0.05)
            refreshed = read_index().get(entry["file_id"])
            if refreshed is None:
                raise FSError("File not found.", 404)
            current = refreshed
        raise FSError("No valid replica is available for this file.", 503)

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        def operation(username):
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission level. Use one of: full, writable, readonly, private.")
            file_id = make_file_id(username, file_name)
            lock = FileLock("file_{}".format(file_id))
            if not lock.acquire(wait=0.0, owner=username):
                raise FSError(BUSY_MESSAGE, 409)
            try:
                if file_id in read_index():
                    raise FSError("File already exists.", 409)
                locations = self._replicate(username, file_id, "")
                if not locations:
                    raise FSError("No storage server is available.", 503)
                now = now_iso()
                entry = {
                    "file_id": file_id,
                    "file_name": file_name,
                    "owner": username,
                    "created_at": now,
                    "updated_at": now,
                    "size": 0,
                    "checksum": sha256_text(""),
                    "locations": locations,
                }

                def put(index):
                    index[file_id] = entry

                update_index(put)
                update_permission(file_id, permission)
            finally:
                lock.release()
            log_operation(username, "CREATE_FILE", file_id, permission, "PASS", "SUCCESS")
            return None

        return self._execute(session_id, "CREATE_FILE", file_name,
                             {"permission": permission}, operation)

    def read_file(self, session_id, file_name):
        def operation(username):
            entry = self._resolve(username, file_name)
            if entry is None:
                raise FSError("File not found.", 404)
            level = self._authorize(username, entry, "read", "READ_FILE")
            content = self._read_valid_copy(entry)
            log_operation(username, "READ_FILE", entry["file_id"], level, "PASS", "SUCCESS")
            return content

        return self._execute(session_id, "READ_FILE", file_name, {}, operation)

    def write_file(self, session_id, file_name, content):
        def operation(username):
            entry = self._resolve(username, file_name)
            if entry is None:
                raise FSError("File not found.", 404)
            size = len(content.encode("utf-8"))
            if size > MAX_FILE_BYTES:
                raise FSError("File exceeds the 500KB size limit.", 413)
            level = self._authorize(username, entry, "write", "WRITE_FILE")
            lock = FileLock("file_{}".format(entry["file_id"]))
            if not lock.acquire(wait=0.0, owner=username):
                raise FSError(BUSY_MESSAGE, 409)
            try:
                locations = self._replicate(entry["owner"], entry["file_id"], content)
                if not locations:
                    raise FSError("No storage server is available.", 503)
                fields = {
                    "size": size,
                    "checksum": sha256_text(content),
                    "locations": locations,
                    "updated_at": now_iso(),
                }

                def apply(index):
                    current = index.get(entry["file_id"])
                    if current is not None:
                        current.update(fields)

                update_index(apply)
            finally:
                lock.release()
            log_operation(username, "WRITE_FILE", entry["file_id"], level, "PASS", "SUCCESS")
            return None

        return self._execute(session_id, "WRITE_FILE", file_name,
                             {"size": len(content.encode("utf-8"))}, operation)

    def delete_file(self, session_id, file_name):
        def operation(username):
            entry = self._resolve(username, file_name)
            if entry is None:
                raise FSError("File not found.", 404)
            level = self._authorize(username, entry, "delete", "DELETE_FILE")
            lock = FileLock("file_{}".format(entry["file_id"]))
            if not lock.acquire(wait=0.0, owner=username):
                raise FSError(BUSY_MESSAGE, 409)
            try:
                for server in self.storage.server_names:
                    self.storage.remove_replica(server, entry["owner"], entry["file_id"])
                update_index(lambda index: index.pop(entry["file_id"], None))
                update_permission(entry["file_id"], None)
            finally:
                lock.release()
            log_operation(username, "DELETE_FILE", entry["file_id"], level, "PASS", "SUCCESS")
            return None

        return self._execute(session_id, "DELETE_FILE", file_name, {}, operation)

    def search_files(self, session_id, keyword):
        def operation(username):
            needle = keyword.lower()
            permissions = read_permissions()
            results = []
            for file_id, entry in sorted(read_index().items()):
                if needle not in entry.get("file_name", "").lower():
                    continue
                level = permissions.get(file_id, DEFAULT_PERMISSION)
                results.append({
                    "file_id": file_id,
                    "file_name": entry["file_name"],
                    "owner": entry["owner"],
                    "permission": level,
                    "locations": list(entry.get("locations", [])),
                    "readable": self._is_allowed(username, entry, level, "read"),
                })
            log_operation(username, "SEARCH_FILES", keyword,
                          result="SUCCESS", detail="matches={}".format(len(results)))
            return results

        return self._execute(session_id, "SEARCH_FILES", keyword, {}, operation)

    def list_files(self, session_id, owner=None):
        def operation(username):
            target = owner or username
            permissions = read_permissions()
            rows = []
            for file_id, entry in sorted(read_index().items()):
                if entry.get("owner") != target:
                    continue
                distribution = {
                    server: self.storage.replica_present(server, entry["owner"], file_id)
                    for server in self.storage.server_names
                }
                present = sum(1 for flag in distribution.values() if flag)
                if present == len(distribution):
                    status = "REPLICATED"
                elif present:
                    status = "DEGRADED"
                else:
                    status = "LOST"
                level = permissions.get(file_id, DEFAULT_PERMISSION)
                rows.append({
                    "file_id": file_id,
                    "file_name": entry["file_name"],
                    "owner": target,
                    "permission": level,
                    "size": entry.get("size", 0),
                    "distribution": distribution,
                    "status": status,
                    "readable": self._is_allowed(username, entry, level, "read"),
                })
            log_operation(username, "LIST_FILES", target, result="SUCCESS")
            return rows

        return self._execute(session_id, "LIST_FILES", owner or "-", {}, operation)

    # ------------------------------------------------------------------
    # System operations (no session required)
    # ------------------------------------------------------------------
    def integrity_check(self):
        rows = []
        for file_id, entry in sorted(read_index().items()):
            states, good = self._probe(entry)
            repaired = []
            if good is not None and self._needs_repair(states):
                repaired = self._recover(entry)
                if repaired:
                    states, good = self._probe(entry)
            if good is None:
                status = "LOST"
            elif all(state == "OK" for state in states.values()):
                status = "RECOVERED" if repaired else "CONSISTENT"
            else:
                status = "DEGRADED"
            rows.append({
                "file_id": file_id,
                "status": status,
                "replicas": states,
                "repaired": repaired,
            })
        log_operation("system", "INTEGRITY_CHECK", "*", result="SUCCESS",
                      detail="files={}".format(len(rows)))
        return rows

    def status_report(self):
        files = []
        for file_id, entry in sorted(read_index().items()):
            files.append({
                "file_id": file_id,
                "owner": entry.get("owner"),
                "locations": list(entry.get("locations", [])),
            })
        return {
            "active_clients": self.sessions.active_sessions(),
            "servers": self.storage.status_map(),
            "files": files,
        }

    def config_info(self):
        cfg = load_system_config()
        return {
            "storage_server_count": len(self.storage.server_names),
            "max_clients": cfg["max_clients"],
            "cache_size": cfg["cache_size"],
            "operation_timeout": cfg["operation_timeout"],
        }

    def init_system(self):
        ensure_dirs()
        ensure_default_config()
        log_operation("system", "INIT_SYSTEM", "-", result="SUCCESS")

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            remove_tree_contents(directory)
        ensure_dirs()
        log_operation("system", "CLEANUP", "-", result="SUCCESS")
