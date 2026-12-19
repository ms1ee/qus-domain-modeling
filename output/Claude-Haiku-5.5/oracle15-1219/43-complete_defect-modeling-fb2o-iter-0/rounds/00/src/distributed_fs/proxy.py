"""Proxy server: authentication, access control, file operations, and admin commands."""

import os
import re
import shutil
import time

from distributed_fs.config import UserStore, load_system_config
from distributed_fs.errors import FSError
from distributed_fs.locking import OperationQueue, ResourceLock, safe_name
from distributed_fs.logger import log_operation
from distributed_fs.metadata import FileIndex, make_file_id
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.permissions import LEVELS, is_allowed, verify
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster, StorageServer

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _timestamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    """Mediates every client request to the storage servers."""

    def __init__(self):
        ensure_base_dirs()
        self.system_config = load_system_config()
        self.timeout = self.system_config["operation_timeout"]
        self.max_file_size = self.system_config["max_file_size"]
        self.users = UserStore()
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self.index = FileIndex(timeout=self.timeout)
        self.cluster = StorageCluster([
            StorageServer(name, os.path.join(SERVERS_DIR, name))
            for name in self.system_config["storage_servers"]
        ])

    # ----- helpers -----

    def _require_session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    @staticmethod
    def _validate_name(file_name):
        if not file_name or not NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")

    def _file_lock(self, file_id):
        return ResourceLock(f"file_{file_id}", timeout=self.timeout)

    def _run(self, session, operation, target, action, record_queue=True):
        """Execute a mutating action with queue record and operation logging."""
        user = session["username"]
        queue_path = None
        if record_queue:
            queue_path = OperationQueue.record(session["client_id"], user, operation, target)
        try:
            result = action()
        except FSError as exc:
            log_operation(user, operation, target, "FAILED", f"reason={exc}")
            if queue_path:
                OperationQueue.complete(queue_path, "FAILED")
            raise
        log_operation(user, operation, target, "SUCCESS")
        if queue_path:
            OperationQueue.complete(queue_path, "SUCCESS")
        return result

    # ----- authentication -----

    def login(self, username, password, client_id=None):
        reason = self.users.check(username, password)
        if reason is not None:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", f"reason={reason}")
            raise FSError(reason)
        cid = client_id or f"client_{os.getpid()}"
        session_id = self.sessions.create(username, cid)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={cid}")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Not logged in.")
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ----- access control -----

    def check_access(self, session_id, file_name, operation):
        """Resolve the file and verify the permission; return the index entry."""
        session = self._require_session(session_id)
        self._validate_name(file_name)
        entry = self.index.resolve(session["username"], file_name)
        if entry is None:
            raise FSError("File not found.")
        if not verify(session["username"], entry["owner"], entry["permission"],
                      operation, entry["file_id"]):
            raise FSError("Permission denied.")
        return entry

    # ----- file operations -----

    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        self._validate_name(file_name)
        level = str(permission).lower()
        if level not in LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        user = session["username"]
        file_id = make_file_id(user, file_name)

        def action():
            with self._file_lock(file_id):
                if self.index.get(file_id) is not None:
                    raise FSError("File already exists.")
                self.cluster.write_replicas(user, file_id, "")
                now = _timestamp()
                entry = {
                    "file_id": file_id,
                    "file_name": file_name,
                    "owner": user,
                    "permission": level,
                    "size": 0,
                    "created": now,
                    "modified": now,
                }
                self.index.put(file_id, entry)
            return entry

        return self._run(session, "CREATE_FILE", file_id, action)

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        entry = self.check_access(session_id, file_name, "read")
        content = self.cluster.read_with_recovery(entry["owner"], entry["file_id"],
                                                  session["username"])
        log_operation(session["username"], "READ_FILE", entry["file_id"], "SUCCESS",
                      "source=storage")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        self._validate_name(file_name)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        entry = self.check_access(session_id, file_name, "write")
        file_id, owner = entry["file_id"], entry["owner"]

        def action():
            with self._file_lock(file_id):
                self.cluster.write_replicas(owner, file_id, content)
                updated = dict(entry, size=size, modified=_timestamp())
                self.index.put(file_id, updated)
            return updated

        self._run(session, "WRITE_FILE", file_id, action)

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        entry = self.check_access(session_id, file_name, "delete")
        file_id, owner = entry["file_id"], entry["owner"]

        def action():
            with self._file_lock(file_id):
                self.cluster.delete_replicas(owner, file_id)
                self.index.remove(file_id)

        self._run(session, "DELETE_FILE", file_id, action)

    def search(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        needle = str(keyword).lower()
        files = self.index.all()
        results = {}
        for server in self.cluster.servers:
            for owner, file_id in server.scan():
                entry = files.get(file_id)
                if entry is None or entry.get("owner") != owner:
                    continue
                if needle not in entry.get("file_name", "").lower():
                    continue
                if not is_allowed(user, owner, entry["permission"], "read"):
                    continue
                record = results.setdefault(file_id, {
                    "file_id": file_id,
                    "file_name": entry["file_name"],
                    "owner": owner,
                    "permission": entry["permission"],
                    "locations": [],
                })
                record["locations"].append(server.name)
        log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return [results[k] for k in sorted(results)]

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        user = session["username"]
        target_owner = owner or user
        output = []
        for file_id, entry in sorted(self.index.all().items()):
            if entry.get("owner") != target_owner:
                continue
            if not is_allowed(user, entry["owner"], entry["permission"], "read"):
                continue
            output.append(dict(entry, locations=self.cluster.locations(entry["owner"], file_id)))
        log_operation(user, "LIST_FILES", target_owner, "SUCCESS", f"count={len(output)}")
        return output

    def integrity(self, session_id):
        session = self._require_session(session_id)
        results = []
        for file_id, entry in sorted(self.index.all().items()):
            info = self.cluster.check_integrity(entry["owner"], file_id)
            results.append(dict(info, file_id=file_id, file_name=entry.get("file_name")))
        log_operation(session["username"], "INTEGRITY_CHECK", "-", "SUCCESS",
                      f"files={len(results)}")
        return results

    # ----- status and administration -----

    def status(self):
        active = [
            {
                "client_id": s.get("client_id"),
                "username": s.get("username"),
                "login_status": s.get("login_status"),
                "login_time": s.get("login_time"),
            }
            for s in self.sessions.active()
        ]
        files = []
        for file_id, entry in sorted(self.index.all().items()):
            files.append({
                "file_id": file_id,
                "locations": self.cluster.locations(entry["owner"], file_id),
            })
        return {
            "active_clients": active,
            "storage_servers": self.cluster.status(),
            "files": files,
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.system_config["storage_servers"]),
            "max_clients": self.system_config["max_clients"],
            "cache_capacity_limit": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def init(self):
        ensure_base_dirs()
        load_system_config()
        UserStore()
        return True

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/) and keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        self.index.clear()
        ensure_base_dirs()
        return True
