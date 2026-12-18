"""Proxy server: authentication, permission checks, operation queue, replication and recovery."""

import os
import re
import shutil
import time
import uuid

from distributed_fs.auth import Authenticator, SessionManager, make_client_id
from distributed_fs.config import ensure_layout, load_system_config
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import write_json
from distributed_fs.locking import ResourceLock
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, TEMP_DIR
from distributed_fs.permissions import PERMISSION_LEVELS, PermissionManager
from distributed_fs.storage import StorageCluster, load_index, sha256_hex, update_index

_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_FILE_BUSY = "File is being written by another process. Please retry later."


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def make_file_id(owner, file_name):
    return "%s_%s" % (owner, file_name)


def _validate_name(file_name):
    if not file_name or not _NAME_PATTERN.fullmatch(file_name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 128 characters).")


def _empty_directory(path):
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
    """Coordinates all file operations between clients and storage servers."""

    def __init__(self):
        ensure_layout()
        cfg = load_system_config()
        self.server_names = list(cfg["storage_servers"])
        self.system_config = {
            "cache_size": int(cfg["cache_capacity"]),
            "max_clients": int(cfg["max_clients"]),
            "operation_timeout": int(cfg["operation_timeout"]),
            "storage_server_count": len(self.server_names),
            "max_file_size": int(cfg["max_file_size"]),
        }
        self.timeout = self.system_config["operation_timeout"]
        self.storage = StorageCluster(self.server_names)
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self.authenticator = Authenticator()
        self.permissions = PermissionManager()

    # ----- session handling -------------------------------------------------

    def _require_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        session = self.sessions.get_session(session_id)
        if session is None:
            raise FSError("Session is no longer valid. Please login again.")
        return session

    def login(self, username, password):
        client_id = make_client_id()
        try:
            self.authenticator.authenticate(username, password)
            session = self.sessions.create_session(username, client_id)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session["session_id"]

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.remove_session(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ----- operation queue --------------------------------------------------

    def _enqueue(self, client_id, operation, target):
        record = {
            "request_id": uuid.uuid4().hex,
            "client_id": client_id,
            "request_timestamp": _now(),
            "operation_type": operation,
            "target_file": target,
            "status": "pending",
            "status_code": None,
            "message": None,
        }
        path = os.path.join(TEMP_DIR, "queue_%d_%s.json" % (time.time_ns(), record["request_id"][:8]))
        write_json(path, record)
        return path, record

    @staticmethod
    def _complete(path, record, code, message):
        record["status_code"] = code
        record["message"] = message
        record["status"] = "completed" if code == 0 else "failed"
        record["completed_at"] = _now()
        write_json(path, record)

    def _run(self, session, operation, target, action):
        path, record = self._enqueue(session["client_id"], operation, target)
        try:
            result = action()
        except FSError as exc:
            self._complete(path, record, 1, str(exc))
            log_operation(session["username"], operation, target, "FAILED: %s" % exc)
            raise
        self._complete(path, record, 0, "OK")
        return result

    # ----- lookup and permissions -------------------------------------------

    def _locate(self, user, file_name):
        index = load_index()
        own_id = make_file_id(user, file_name)
        if own_id in index and index[own_id].get("owner") == user:
            return own_id, index[own_id]
        for file_id in sorted(index):
            entry = index[file_id]
            if entry.get("name") == file_name:
                return file_id, entry
        raise FSError("File not found.")

    def _authorize(self, user, file_name, operation):
        file_id, entry = self._locate(user, file_name)
        level = self.permissions.get_level(file_id)
        allowed = PermissionManager.check(user, entry["owner"], level, operation)
        if allowed:
            result = "GRANTED (%s)" % operation
        else:
            result = "DENIED (%s)" % operation
        log_operation(user, "PERMISSION_CHECK", file_id, result, level)
        if not allowed:
            raise FSError("Permission denied.")
        return file_id, entry, level

    def _read_content(self, user, file_id, entry):
        good, states = self.storage.check_replicas(entry["owner"], entry["name"], entry.get("checksum"))
        if good is None:
            raise FSError("File content is unavailable on all storage servers.")
        repaired = self.storage.repair_replicas(entry["owner"], entry["name"], good, states)
        for server in repaired:
            log_operation(user, "RECOVER_REPLICA", file_id, "RECOVERED on %s" % server)
        return good.decode("utf-8")

    # ----- file operations --------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        _validate_name(file_name)
        level = (permission or "").strip().lower()
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = make_file_id(user, file_name)

        def action():
            with ResourceLock(file_id, self.timeout, 0.0, _FILE_BUSY):
                if file_id in load_index():
                    raise FSError("File already exists.")
                now = _now()
                data = b""
                written = self.storage.write_replicas(user, file_name, data)

                def add_entry(index):
                    index[file_id] = {
                        "owner": user,
                        "name": file_name,
                        "size": len(data),
                        "checksum": sha256_hex(data),
                        "created": now,
                        "modified": now,
                        "replicas": written,
                    }

                update_index(add_entry, self.timeout)
                self.permissions.set_level(file_id, level)
            log_operation(user, "CREATE_FILE", file_id, "SUCCESS", level)
            return file_id

        return self._run(session, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]

        def action():
            file_id, entry, level = self._authorize(user, file_name, "read")
            content = self._read_content(user, file_id, entry)
            log_operation(user, "READ_FILE", file_id, "SUCCESS", level)
            return content

        return self._run(session, "READ_FILE", file_name, action)

    def authorize_read(self, session_id, file_name):
        """Verify that the current user may read file_name (used before cache hits)."""
        session = self._require_session(session_id)
        _, entry, _ = self._authorize(session["username"], file_name, "read")
        return entry["owner"]

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        if content is None:
            content = ""
        data = str(content).encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise FSError("File content exceeds the 500KB limit.")

        def action():
            file_id, entry, level = self._authorize(user, file_name, "write")
            with ResourceLock(file_id, self.timeout, 0.0, _FILE_BUSY):
                written = self.storage.write_replicas(entry["owner"], entry["name"], data)
                checksum = sha256_hex(data)
                modified = _now()

                def update(index):
                    if file_id in index:
                        index[file_id].update(size=len(data), checksum=checksum,
                                              modified=modified, replicas=written)

                update_index(update, self.timeout)
            log_operation(user, "WRITE_FILE", file_id, "SUCCESS", level)
            return entry["owner"]

        return self._run(session, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]

        def action():
            file_id, entry, level = self._authorize(user, file_name, "delete")
            with ResourceLock(file_id, self.timeout, 0.0, _FILE_BUSY):
                self.storage.delete_replicas(entry["owner"], entry["name"])
                update_index(lambda index: index.pop(file_id, None), self.timeout)
                self.permissions.remove_level(file_id)
            log_operation(user, "DELETE_FILE", file_id, "SUCCESS", level)
            return entry["owner"]

        return self._run(session, "DELETE_FILE", file_name, action)

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        keyword_lower = (keyword or "").lower()
        results = []
        index = load_index()
        for file_id in sorted(index):
            entry = index[file_id]
            if keyword_lower not in entry["name"].lower():
                continue
            level = self.permissions.get_level(file_id)
            if not PermissionManager.check(user, entry["owner"], level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "name": entry["name"],
                "owner": entry["owner"],
                "permission": level,
                "servers": self.storage.existing_replicas(entry["owner"], entry["name"]),
            })
        log_operation(user, "SEARCH_FILES", keyword_lower or "-", "FOUND %d" % len(results))
        return results

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        target = owner or session["username"]
        files = []
        index = load_index()
        for file_id in sorted(index):
            entry = index[file_id]
            if entry["owner"] != target:
                continue
            files.append({
                "file_id": file_id,
                "name": entry["name"],
                "owner": target,
                "size": entry.get("size", 0),
                "permission": self.permissions.get_level(file_id),
                "servers": self.storage.existing_replicas(entry["owner"], entry["name"]),
            })
        return files

    # ----- system operations ------------------------------------------------

    def integrity_check(self):
        index = load_index()
        results = []
        updates = {}
        for file_id in sorted(index):
            entry = index[file_id]
            owner, name = entry["owner"], entry["name"]
            good, states = self.storage.check_replicas(owner, name, entry.get("checksum"))
            repaired = []
            if good is not None:
                repaired = self.storage.repair_replicas(owner, name, good, states)
                for server in repaired:
                    states[server] = "repaired"
                    log_operation("system", "RECOVER_REPLICA", file_id, "RECOVERED on %s" % server)
            if good is None:
                status = "LOST"
            elif any(st in ("offline", "missing", "corrupted") for st in states.values()):
                status = "DEGRADED"
            elif repaired:
                status = "REPAIRED"
            else:
                status = "CONSISTENT"
            updates[file_id] = [s for s, st in states.items() if st in ("ok", "repaired")]
            results.append({"file_id": file_id, "status": status, "replicas": states})

        def apply(idx):
            for file_id, servers in updates.items():
                if file_id in idx:
                    idx[file_id]["replicas"] = servers

        if updates:
            update_index(apply, self.timeout)
        log_operation("system", "INTEGRITY_CHECK", "-", "%d files checked" % len(results))
        return results

    def status(self):
        sessions = self.sessions.list_online()
        active = [{"client_id": s.get("client_id"), "username": s.get("username"),
                   "login_time": s.get("login_time")} for s in sessions]
        index = load_index()
        distribution = []
        for file_id in sorted(index):
            entry = index[file_id]
            distribution.append({
                "file_id": file_id,
                "owner": entry["owner"],
                "servers": self.storage.existing_replicas(entry["owner"], entry["name"]),
            })
        return {
            "active_clients": active,
            "storage_servers": self.storage.health_report(),
            "file_distribution": distribution,
        }

    def config_summary(self):
        return {
            "storage_servers": self.system_config["storage_server_count"],
            "max_clients": self.system_config["max_clients"],
            "cache_capacity": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def init_system(self):
        ensure_layout()
        log_operation("system", "INIT_SYSTEM", "-", "SUCCESS")

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _empty_directory(directory)
        ensure_layout()
