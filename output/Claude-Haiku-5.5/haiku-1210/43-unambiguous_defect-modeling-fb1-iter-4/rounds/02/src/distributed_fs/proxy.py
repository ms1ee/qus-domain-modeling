"""Proxy server.

Validates sessions, enforces permissions, serializes writes with file locks,
records every request in the operation queue and writes the operation log.
"""

import datetime
import os
import shutil

from distributed_fs import oplog, opqueue, paths, protocol, settings
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.permissions import PERMISSION_LEVELS, PermissionManager
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageCluster
from distributed_fs.store import JsonStore

BUSY_MESSAGE = "File is being written by another process, please retry later."
FORBIDDEN_MESSAGE = "Permission denied."
INVALID_SESSION_MESSAGE = "Session is invalid or expired. Please login first."
MAX_NAME_LENGTH = 128
INVALID_NAME_CHARS = set('/\\:*?"<>|')


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def validate_file_name(file_name):
    if (not file_name or len(file_name) > MAX_NAME_LENGTH or file_name in (".", "..")
            or any(ch in INVALID_NAME_CHARS or ch.isspace() for ch in file_name)):
        raise DFSError("Invalid file name.")


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass


class Proxy:
    def __init__(self):
        settings.ensure_config_files()
        self.config = settings.load_system_config()
        self.server_ids = list(self.config["storage_servers"])
        paths.ensure_layout(self.server_ids)
        self.timeout = self.config["operation_timeout"]
        self.max_file_size = self.config["max_file_size"]
        self.system_config = {
            "cache_size": self.config["cache_capacity_limit"],
            "storage_servers": list(self.server_ids),
            "storage_server_count": len(self.server_ids),
            "max_clients": self.config["max_clients"],
            "operation_timeout": self.timeout,
            "max_file_size": self.max_file_size,
        }
        self.storage = StorageCluster(self.server_ids)
        self.index = JsonStore(paths.INDEX_FILE, dict, "file_index", self.timeout)
        self.permissions = PermissionManager(self.timeout)
        self.sessions = SessionStore(self.config["max_clients"], self.timeout)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _session_info(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise DFSError(INVALID_SESSION_MESSAGE)
        return info

    def _level(self, identifier):
        return self.permissions.get_level(identifier) or "private"

    def _authorize(self, username, identifier, owner, operation):
        level = self._level(identifier)
        allowed = PermissionManager.is_allowed(username, owner, level, operation)
        result = "GRANTED" if allowed else "DENIED"
        oplog.log_operation(username, "PERMISSION_CHECK", identifier, result,
                            f"operation={operation} permission={level} owner={owner}")
        if not allowed:
            raise DFSError(FORBIDDEN_MESSAGE)

    def _resolve(self, username, file_name):
        """Find the user's own file first, otherwise another user's file of that name."""
        index = self.index.read()
        own = f"{username}_{file_name}"
        if own in index:
            return own, index[own]
        for identifier in sorted(index):
            if index[identifier].get("file_name") == file_name:
                return identifier, index[identifier]
        raise DFSError("File not found.")

    def _lock_file(self, identifier, wait_seconds=1.0):
        lock = FileLock(f"file_{identifier}", self.timeout, wait_seconds)
        if not lock.acquire():
            raise DFSError(BUSY_MESSAGE)
        return lock

    def _run(self, session_id, operation, target, parameters, func):
        """Validate the session, record the request in the queue, execute and log."""
        info = self._session_info(session_id)
        username = info["username"]
        request = protocol.build_request(info["client_id"], username, operation,
                                         target, parameters)
        queue_path = opqueue.enqueue(request)
        try:
            result = func(username)
        except DFSError as exc:
            status = 403 if str(exc) == FORBIDDEN_MESSAGE else 400
            opqueue.complete(queue_path, protocol.make_response(status, str(exc)))
            oplog.log_operation(username, operation, target, "FAILED", str(exc))
            raise
        except Exception as exc:
            opqueue.complete(queue_path, protocol.make_response(500, f"Internal error: {exc}"))
            oplog.log_operation(username, operation, target, "ERROR", str(exc))
            raise
        opqueue.complete(queue_path, protocol.make_response(200, "OK"))
        oplog.log_operation(username, operation, target, "SUCCESS",
                            f"client={info['client_id']}")
        return result

    def _check_one(self, identifier):
        """Verify and repair all replicas of one file under its lock."""
        lock = FileLock(f"file_{identifier}", self.timeout, wait_seconds=1.0)
        if not lock.acquire():
            return {"identifier": identifier, "file_name": identifier,
                    "statuses": {}, "consistency": "busy"}
        try:
            entry = self.index.read().get(identifier)
            if entry is None:
                return None
            good, statuses = self.storage.fetch(entry["owner"], identifier, entry["checksum"])
            if good is None:
                consistency = "unrecoverable"
            elif all(status == "ok" for status in statuses.values()):
                consistency = "consistent"
            else:
                self.storage.repair(entry["owner"], identifier, good, statuses)
                fixed = all(status in ("ok", "recovered") for status in statuses.values())
                consistency = "recovered" if fixed else "degraded"
                oplog.log_operation("system", "RECOVER_REPLICA", identifier,
                                    consistency.upper(), f"statuses={statuses}")
            return {"identifier": identifier, "file_name": entry.get("file_name", identifier),
                    "statuses": statuses, "consistency": consistency}
        finally:
            lock.release()

    # ------------------------------------------------------------------
    # Session operations
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        users = settings.load_users()
        if username not in users or users[username] != password:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED", f"client={client_id}")
            raise DFSError("Invalid username or password.")
        session_id = self.sessions.register(username, str(client_id))
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                            f"client={client_id} session={session_id}")
        return session_id

    def logout(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise DFSError("You are not logged in.")
        self.sessions.remove(session_id)
        oplog.log_operation(info["username"], "LOGOUT", "-", "SUCCESS",
                            f"client={info['client_id']}")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission="private"):
        def operation(username):
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise DFSError("Invalid permission. Use full, writable, readonly or private.")
            identifier = f"{username}_{file_name}"
            lock = self._lock_file(identifier)
            try:
                if identifier in self.index.read():
                    raise DFSError("File already exists.")
                data = b""
                written = self.storage.write_replicas(username, identifier, data)
                if not written:
                    raise DFSError("No storage server available.")
                entry = {
                    "identifier": identifier,
                    "file_name": file_name,
                    "owner": username,
                    "created_at": _now(),
                    "updated_at": _now(),
                    "size": 0,
                    "checksum": StorageCluster.checksum(data),
                    "replicas": list(self.server_ids),
                }

                def mutate(index):
                    index[identifier] = entry

                self.index.update(mutate)
                self.permissions.set_level(identifier, permission)
            finally:
                lock.release()
            if len(written) < len(self.server_ids):
                oplog.log_operation(username, "CREATE_FILE_DEGRADED", identifier, "PARTIAL",
                                    f"written_to={','.join(written)}")
            return identifier

        return self._run(session_id, "CREATE_FILE", file_name, {"permission": permission},
                         operation)

    def read_file(self, session_id, file_name):
        def operation(username):
            identifier, entry = self._resolve(username, file_name)
            self._authorize(username, identifier, entry["owner"], "read")
            good, statuses = self.storage.fetch(entry["owner"], identifier, entry["checksum"])
            if good is None:
                raise DFSError("No valid replica available for this file.")
            if any(status != "ok" for status in statuses.values()):
                self._check_one(identifier)
            return good.decode("utf-8", errors="replace")

        return self._run(session_id, "READ_FILE", file_name, {}, operation)

    def write_file(self, session_id, file_name, content):
        def operation(username):
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise DFSError(f"File exceeds the maximum size of {self.max_file_size // 1024}KB.")
            identifier, entry = self._resolve(username, file_name)
            self._authorize(username, identifier, entry["owner"], "write")
            lock = self._lock_file(identifier)
            try:
                written = self.storage.write_replicas(entry["owner"], identifier, data)
                if not written:
                    raise DFSError("No storage server available.")
                checksum = StorageCluster.checksum(data)

                def mutate(index):
                    if identifier in index:
                        index[identifier].update(size=len(data), checksum=checksum,
                                                 updated_at=_now())

                self.index.update(mutate)
            finally:
                lock.release()
            if len(written) < len(self.server_ids):
                oplog.log_operation(username, "WRITE_FILE_DEGRADED", identifier, "PARTIAL",
                                    f"written_to={','.join(written)}")
            return identifier

        return self._run(session_id, "WRITE_FILE", file_name, {"size": len(content)}, operation)

    def delete_file(self, session_id, file_name):
        def operation(username):
            identifier, entry = self._resolve(username, file_name)
            self._authorize(username, identifier, entry["owner"], "delete")
            lock = self._lock_file(identifier)
            try:
                self.storage.remove_replicas(entry["owner"], identifier)

                def mutate(index):
                    index.pop(identifier, None)

                self.index.update(mutate)
                self.permissions.remove(identifier)
            finally:
                lock.release()
            return identifier

        return self._run(session_id, "DELETE_FILE", file_name, {}, operation)

    def search_files(self, session_id, keyword):
        def operation(username):
            lowered = keyword.lower()
            index = self.index.read()
            results = []
            for identifier in sorted(index):
                entry = index[identifier]
                if lowered not in entry.get("file_name", "").lower():
                    continue
                level = self._level(identifier)
                if not PermissionManager.is_allowed(username, entry["owner"], level, "read"):
                    continue
                results.append({
                    "identifier": identifier,
                    "file_name": entry["file_name"],
                    "owner": entry["owner"],
                    "permission": level,
                    "locations": self.storage.locations(entry["owner"], identifier),
                })
            return results

        return self._run(session_id, "SEARCH_FILES", keyword, {}, operation)

    def list_files(self, session_id, owner=None):
        def operation(username):
            owner_name = owner or username
            index = self.index.read()
            results = []
            for identifier in sorted(index):
                entry = index[identifier]
                if entry.get("owner") != owner_name:
                    continue
                level = self._level(identifier)
                if not PermissionManager.is_allowed(username, owner_name, level, "read"):
                    continue
                _, statuses = self.storage.fetch(owner_name, identifier, entry["checksum"])
                results.append({
                    "identifier": identifier,
                    "file_name": entry["file_name"],
                    "owner": owner_name,
                    "permission": level,
                    "size": entry.get("size", 0),
                    "replicas": statuses,
                })
            return results

        return self._run(session_id, "LIST_FILES", owner or "-", {}, operation)

    # ------------------------------------------------------------------
    # System operations (no session required)
    # ------------------------------------------------------------------
    def check_integrity(self):
        report = []
        for identifier in sorted(self.index.read()):
            item = self._check_one(identifier)
            if item is not None:
                report.append(item)
        oplog.log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}")
        return report

    def system_status(self):
        health = self.storage.health_report()
        index = self.index.read()
        distribution = {sid: 0 for sid in self.server_ids}
        for identifier, entry in index.items():
            for sid in self.storage.locations(entry["owner"], identifier):
                distribution[sid] += 1
        return {
            "active_clients": self.sessions.list_active(),
            "storage_servers": {
                sid: {"path": paths.server_root(sid), "healthy": health[sid]}
                for sid in self.server_ids
            },
            "file_distribution": distribution,
            "file_count": len(index),
        }

    def initialize_system(self):
        settings.ensure_config_files()
        paths.ensure_layout(self.server_ids)

    def cleanup_system(self):
        """Delete all user data; configuration files in config/ are preserved."""
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(directory)
        self.sessions.clear()
        paths.ensure_layout(self.server_ids)
        oplog.log_operation("system", "CLEANUP", "-", "SUCCESS")
