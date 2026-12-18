"""Proxy layer: coordinates sessions, permissions, storage, queues and logging."""
import os
import re
import shutil
import time

from distributed_fs import config_store, paths, permissions
from distributed_fs.errors import DFSError
from distributed_fs.file_index import FileIndex
from distributed_fs.locking import ResourceLock
from distributed_fs.op_log import OperationLog
from distributed_fs.op_queue import OperationQueue
from distributed_fs.session import SessionManager
from distributed_fs.storage import OK, StorageCluster, sha256_hex

MAX_FILE_BYTES = 500 * 1024
FILE_NAME_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")
BUSY_MESSAGE = "File is being written by another process. Please retry later."


def validate_file_name(file_name):
    if not file_name or file_name in (".", "..") or not FILE_NAME_PATTERN.fullmatch(file_name):
        raise DFSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        config_store.ensure_config()
        paths.ensure_base_dirs()
        raw = config_store.load_system_config()
        servers = [str(name) for name in raw["storage_servers"]]
        self.system_config = {
            "cache_size": int(raw["cache_capacity"]),
            "max_clients": int(raw["max_clients"]),
            "operation_timeout": int(raw["operation_timeout"]),
            "storage_servers": servers,
            "storage_server_count": len(servers),
        }
        self.timeout = self.system_config["operation_timeout"]
        self.log = OperationLog()
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self.index = FileIndex(self.timeout)
        self.storage = StorageCluster(servers)
        self.queue = OperationQueue(self.timeout)
        self.recover_all()

    # ----- helpers -------------------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise DFSError("Please login first. Usage: login <username> <password>")
        entry = self.sessions.get(session_id)
        return entry["username"], entry

    def _resolve(self, user, file_name):
        files = self.index.load()
        own_id = "{}_{}".format(user, file_name)
        if own_id in files:
            return own_id, files[own_id]
        for file_id, entry in sorted(files.items()):
            if entry.get("file_name") == file_name:
                return file_id, entry
        raise DFSError("File not found.")

    def _check(self, user, file_id, entry, operation):
        is_owner = entry.get("owner") == user
        level = entry.get("permission", "private")
        allowed = permissions.is_allowed(level, operation, is_owner)
        self.log.permission_check(user, operation, file_id, level, allowed)
        if not allowed:
            raise DFSError("Permission denied.")

    @staticmethod
    def _clear_directory(directory):
        if not os.path.isdir(directory):
            return
        for name in os.listdir(directory):
            target = os.path.join(directory, name)
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target, ignore_errors=True)
            else:
                try:
                    os.remove(target)
                except OSError:
                    pass

    def recover_all(self):
        """Check every file's replicas and recover any unavailable copies."""
        for file_id, entry in sorted(self.index.load().items()):
            repaired = self.storage.repair(file_id, entry)
            if repaired:
                self.log.record("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                                "servers={}".format(",".join(repaired)))

    # ----- sessions ------------------------------------------------------
    def login(self, username, password, client_id):
        users = config_store.load_users()
        try:
            session_id = self.sessions.login(username, password, users, client_id, os.getpid())
        except DFSError as exc:
            self.log.record(username, "LOGIN_FAILED", "-", "FAILURE",
                            "client={} reason={}".format(client_id, exc))
            raise
        self.log.record(username, "LOGIN_SUCCESS", "-", "SUCCESS", "client={}".format(client_id))
        return session_id

    def logout(self, session_id):
        user, session = self._session(session_id)
        self.sessions.logout(session_id)
        self.log.record(user, "LOGOUT", "-", "SUCCESS", "client={}".format(session.get("client_id")))

    def active_session_count(self):
        return len(self.sessions.active_sessions())

    # ----- file operations -----------------------------------------------
    def create_file(self, session_id, file_name, permission):
        user, session = self._session(session_id)
        validate_file_name(file_name)
        if not permissions.is_valid_level(permission):
            raise DFSError("Invalid permission level. Use full, writable, readonly or private.")
        file_id = "{}_{}".format(user, file_name)
        if file_id in self.index.load():
            raise DFSError("File already exists.")
        lock = ResourceLock("file_" + file_id, self.timeout)
        if not lock.acquire(blocking=False):
            raise DFSError(BUSY_MESSAGE)
        try:
            self.queue.enqueue(file_name, session["client_id"], "CREATE_FILE")
            data = b""
            self.storage.write_replicas(file_id, user, data)
            new_entry = {
                "owner": user,
                "file_name": file_name,
                "permission": permission,
                "created_time": _now(),
                "modified_time": _now(),
                "size": 0,
                "checksum": sha256_hex(data),
                "replicas": list(self.storage.server_ids),
            }

            def _add(files):
                if file_id in files:
                    raise DFSError("File already exists.")
                files[file_id] = new_entry

            self.index.mutate(_add)
        finally:
            lock.release()
        self.log.record(user, "CREATE_FILE", file_id, "SUCCESS",
                        "permission={} client={}".format(permission, session["client_id"]))

    def read_file(self, session_id, file_name):
        user, session = self._session(session_id)
        file_id, entry = self._resolve(user, file_name)
        self._check(user, file_id, entry, "read")
        data, repaired = self.storage.read_verified(file_id, entry)
        if repaired:
            self.log.record("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                            "servers={}".format(",".join(repaired)))
        self.log.record(user, "READ_FILE", file_id, "SUCCESS",
                        "source=server client={}".format(session["client_id"]))
        return data.decode("utf-8", errors="replace")

    def file_version(self, session_id, file_name):
        """Return the current checksum of a file after a read permission check."""
        user, _ = self._session(session_id)
        file_id, entry = self._resolve(user, file_name)
        self._check(user, file_id, entry, "read")
        return entry.get("checksum", "")

    def write_file(self, session_id, file_name, content):
        user, session = self._session(session_id)
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > MAX_FILE_BYTES:
            raise DFSError("File too large. Maximum size is 500KB.")
        file_id, entry = self._resolve(user, file_name)
        self._check(user, file_id, entry, "write")
        lock = ResourceLock("file_" + file_id, self.timeout)
        if not lock.acquire(blocking=False):
            raise DFSError(BUSY_MESSAGE)
        try:
            self.queue.enqueue(file_name, session["client_id"], "WRITE_FILE")
            checksum = sha256_hex(data)
            self.storage.write_replicas(file_id, entry["owner"], data)

            def _update(files):
                current = files.get(file_id)
                if current is None:
                    raise DFSError("File not found.")
                current["size"] = len(data)
                current["checksum"] = checksum
                current["modified_time"] = _now()

            self.index.mutate(_update)
        finally:
            lock.release()
        self.log.record(user, "WRITE_FILE", file_id, "SUCCESS",
                        "size={} client={}".format(len(data), session["client_id"]))
        return checksum

    def delete_file(self, session_id, file_name):
        user, session = self._session(session_id)
        file_id, entry = self._resolve(user, file_name)
        self._check(user, file_id, entry, "delete")
        lock = ResourceLock("file_" + file_id, self.timeout)
        if not lock.acquire(blocking=False):
            raise DFSError(BUSY_MESSAGE)
        try:
            self.queue.enqueue(file_name, session["client_id"], "DELETE_FILE")
            self.storage.remove_replicas(file_id, entry)
            self.index.mutate(lambda files: files.pop(file_id, None))
        finally:
            lock.release()
        self.log.record(user, "DELETE_FILE", file_id, "SUCCESS", "client={}".format(session["client_id"]))

    def list_files(self, session_id, owner=None):
        user, _ = self._session(session_id)
        target = owner or user
        rows = []
        for file_id, entry in sorted(self.index.load().items()):
            if entry.get("owner") != target:
                continue
            readable = permissions.is_allowed(entry.get("permission", "private"), "read",
                                              entry.get("owner") == user)
            if not readable:
                continue
            rows.append({
                "file_id": file_id,
                "file_name": entry.get("file_name"),
                "owner": entry.get("owner"),
                "permission": entry.get("permission"),
                "size": entry.get("size", 0),
                "replicas": self.storage.replica_states(file_id, entry),
            })
        self.log.record(user, "LIST_FILES", target, "SUCCESS", "files={}".format(len(rows)))
        return rows

    def search_files(self, session_id, keyword):
        user, _ = self._session(session_id)
        lowered = keyword.lower()
        results = []
        for file_id, entry in sorted(self.index.load().items()):
            if lowered not in str(entry.get("file_name", "")).lower():
                continue
            locations = [sid for sid in entry.get("replicas", [])
                         if self.storage.replica_exists(sid, entry["owner"], file_id)]
            results.append({
                "file_id": file_id,
                "file_name": entry.get("file_name"),
                "owner": entry.get("owner"),
                "permission": entry.get("permission"),
                "locations": locations,
                "readable": permissions.is_allowed(entry.get("permission", "private"), "read",
                                                   entry.get("owner") == user),
            })
        self.log.record(user, "SEARCH_FILES", keyword, "SUCCESS", "matches={}".format(len(results)))
        return results

    def integrity_check(self):
        report = []
        for file_id, entry in sorted(self.index.load().items()):
            states = self.storage.replica_states(file_id, entry)
            repaired = []
            if any(state != OK for state in states.values()):
                repaired = self.storage.repair(file_id, entry)
                if repaired:
                    self.log.record("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                                    "servers={}".format(",".join(repaired)))
                states = self.storage.replica_states(file_id, entry)
            consistent = all(state == OK for state in states.values())
            report.append({
                "file_id": file_id,
                "file_name": entry.get("file_name"),
                "replicas": states,
                "repaired": repaired,
                "consistent": consistent,
            })
        self.log.record("system", "INTEGRITY_CHECK", "-", "SUCCESS", "files={}".format(len(report)))
        return report

    # ----- system --------------------------------------------------------
    def status(self):
        sessions = self.sessions.active_sessions()
        files = self.index.load()
        distribution = {}
        for server_id in self.storage.server_ids:
            distribution[server_id] = sum(
                1 for file_id, entry in files.items()
                if server_id in entry.get("replicas", [])
                and self.storage.replica_exists(server_id, entry.get("owner", ""), file_id)
            )
        return {
            "active_sessions": len(sessions),
            "max_clients": self.system_config["max_clients"],
            "active_users": sorted(str(e.get("username")) for e in sessions.values()),
            "servers": self.storage.server_status(),
            "distribution": distribution,
            "file_count": len(files),
        }

    def initialize(self):
        config_store.ensure_config()
        paths.ensure_base_dirs()
        self.log.record("system", "INIT", "-", "SUCCESS", "")
        return "System initialized."

    def cleanup(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            self._clear_directory(directory)
        self.index.reset()
        paths.ensure_base_dirs()
        self.log.record("system", "CLEANUP", "-", "SUCCESS", "user data removed")

    def config_info(self):
        return dict(self.system_config)
