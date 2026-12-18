"""Proxy server: sits between clients and the storage servers."""
import datetime
import os
import shutil
from contextlib import contextmanager

from distributed_fs.config import ensure_config_files, load_system_config, load_users
from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.logger import OperationLogger
from distributed_fs.operation_queue import complete_operation, submit_operation
from distributed_fs.paths import (CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_layout,
                                  validate_file_name, validate_user_id)
from distributed_fs.permissions import PERMISSION_LEVELS, PermissionManager
from distributed_fs.session import SessionStore
from distributed_fs.storage import StorageCluster


def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


class Proxy:
    def __init__(self):
        ensure_layout()
        ensure_config_files()
        config = load_system_config()
        self.system_config = {
            "storage_servers": list(config["storage_servers"]),
            "max_clients": int(config["max_clients"]),
            "cache_size": int(config["cache_size"]),
            "operation_timeout": int(config["operation_timeout"]),
            "max_file_size": int(config["max_file_size"]),
        }
        self.logger = OperationLogger()
        self.sessions = SessionStore(self.system_config["max_clients"],
                                     self.system_config["operation_timeout"])
        self.permissions = PermissionManager(self.logger, self.system_config["operation_timeout"])
        self.storage = StorageCluster(self.system_config["storage_servers"])

    # ----- helpers -------------------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise FSError("Not logged in. Please login first.")
        record = self.sessions.get(session_id)
        if record is None or record.get("loginStatus") != "online":
            raise FSError("Session is invalid or expired. Please login again.")
        return record

    def _resolve(self, user_id, file_name):
        """Own file first, then another user's file of the same name."""
        own = f"{user_id}_{file_name}"
        if self.storage.replica_exists(user_id, own):
            return user_id, own
        for owner in self.storage.all_owners():
            if owner == user_id:
                continue
            identifier = f"{owner}_{file_name}"
            if self.storage.replica_exists(owner, identifier):
                return owner, identifier
        raise FSError("File not found.")

    def _authorize(self, user_id, owner, identifier, level, operation):
        if not self.permissions.check(user_id, owner, identifier, operation, level):
            raise FSError("Permission denied.")

    @contextmanager
    def _exclusive(self, identifier, user_id):
        lock = ResourceLock(f"file_{identifier}", user_id, self.system_config["operation_timeout"])
        if not lock.acquire(wait_seconds=0.0):
            raise FSError("File is being written by another process, please retry later.")
        try:
            yield lock
        finally:
            lock.release()

    def _record(self, owner, identifier, level):
        created = self.storage.created_at(owner, identifier)
        return {
            "identifier": identifier,
            "name": identifier[len(owner) + 1:],
            "owner": owner,
            "permission": level,
            "size": self.storage.file_size(owner, identifier),
            "created": created.isoformat(timespec="seconds") if created else "-",
            "replicas": self.storage.replica_states(owner, identifier),
        }

    # ----- session management --------------------------------------------
    def login(self, username, password):
        users = load_users()
        entry = users.get(username)
        if not isinstance(entry, dict) or entry.get("password") != password:
            self.logger.log(username or "-", "LOGIN_FAILED", "-", "-", "-", "FAILURE")
            raise FSError("Invalid username or password.")
        user_id = entry.get("userId", username)
        record = {
            "clientId": f"client_{os.getpid()}",
            "username": username,
            "userId": user_id,
            "loginStatus": "online",
            "loginTime": _now_iso(),
            "pid": os.getpid(),
        }
        session_id = self.sessions.register(record)
        self.logger.log(user_id, "LOGIN_SUCCESS", "-", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        record = self.sessions.get(session_id)
        if record is None:
            raise FSError("Not logged in.")
        self.sessions.remove(session_id)
        self.logger.log(record.get("userId"), "LOGOUT", "-", "-", "-", "SUCCESS")
        return record.get("username")

    # ----- file operations -----------------------------------------------
    def create_file(self, session_id, file_name, permission):
        record = self._session(session_id)
        user_id = record["userId"]
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        identifier = f"{user_id}_{file_name}"
        with self._exclusive(identifier, user_id):
            if self.storage.replica_exists(user_id, identifier):
                raise FSError("File already exists.")
            ticket = submit_operation(record["clientId"], "CREATE_FILE", identifier)
            try:
                self.storage.write_replicas(user_id, identifier, b"")
                self.permissions.set_level(identifier, permission)
                complete_operation(ticket, "DONE")
            except Exception:
                complete_operation(ticket, "FAILED")
                raise
        self.logger.log(user_id, "CREATE_FILE", identifier, permission, "OWNER", "SUCCESS")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        record = self._session(session_id)
        user_id = record["userId"]
        validate_file_name(file_name)
        owner, identifier = self._resolve(user_id, file_name)
        level = self.permissions.get_level(identifier)
        self._authorize(user_id, owner, identifier, level, "read")
        content = self.storage.read_content(owner, identifier).decode("utf-8", errors="replace")
        self.logger.log(user_id, "READ_FILE", identifier, level, "GRANTED", "SUCCESS")
        return content

    def check_access(self, session_id, file_name, operation):
        """Verify permission for an operation (used when serving cache hits)."""
        record = self._session(session_id)
        user_id = record["userId"]
        validate_file_name(file_name)
        owner, identifier = self._resolve(user_id, file_name)
        level = self.permissions.get_level(identifier)
        self._authorize(user_id, owner, identifier, level, operation)
        return identifier

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        user_id = record["userId"]
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise FSError("File exceeds the 500KB size limit.")
        owner, identifier = self._resolve(user_id, file_name)
        level = self.permissions.get_level(identifier)
        self._authorize(user_id, owner, identifier, level, "write")
        with self._exclusive(identifier, user_id):
            ticket = submit_operation(record["clientId"], "WRITE_FILE", identifier)
            try:
                self.storage.write_replicas(owner, identifier, data)
                complete_operation(ticket, "DONE")
            except Exception:
                complete_operation(ticket, "FAILED")
                raise
        self.logger.log(user_id, "WRITE_FILE", identifier, level, "GRANTED", "SUCCESS")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        user_id = record["userId"]
        validate_file_name(file_name)
        owner, identifier = self._resolve(user_id, file_name)
        level = self.permissions.get_level(identifier)
        self._authorize(user_id, owner, identifier, level, "delete")
        with self._exclusive(identifier, user_id):
            ticket = submit_operation(record["clientId"], "DELETE_FILE", identifier)
            try:
                self.storage.delete_replicas(owner, identifier)
                self.permissions.remove_level(identifier)
                complete_operation(ticket, "DONE")
            except Exception:
                complete_operation(ticket, "FAILED")
                raise
        self.logger.log(user_id, "DELETE_FILE", identifier, level, "GRANTED", "SUCCESS")
        return "File deleted successfully."

    def list_files(self, session_id, owner=None):
        record = self._session(session_id)
        target = validate_user_id(owner) if owner else record["userId"]
        records = []
        for identifier in self.storage.list_identifiers(target):
            level = self.permissions.get_level(identifier)
            records.append(self._record(target, identifier, level))
        return records

    def search_files(self, session_id, keyword):
        record = self._session(session_id)
        user_id = record["userId"]
        needle = keyword.lower()
        results = []
        for owner, identifier in self.storage.all_files():
            name = identifier[len(owner) + 1:]
            if needle not in name.lower():
                continue
            level = self.permissions.get_level(identifier)
            if not PermissionManager.is_allowed(level, owner == user_id, "read"):
                continue
            results.append(self._record(owner, identifier, level))
        self.logger.log(user_id, "SEARCH_FILES", keyword, "-", "-", f"{len(results)} matches")
        return results

    # ----- system management ---------------------------------------------
    def integrity_check(self):
        results = []
        for owner, identifier in self.storage.all_files():
            states = self.storage.replica_states(owner, identifier)
            if all(state == "OK" for state in states.values()):
                status = "CONSISTENT"
            else:
                repaired = self.storage.recover(owner, identifier)
                if repaired is None:
                    status = "UNRECOVERABLE"
                else:
                    states = self.storage.replica_states(owner, identifier)
                    status = ("RECOVERED" if all(s == "OK" for s in states.values())
                              else "PARTIALLY_RECOVERED")
            results.append({"identifier": identifier, "owner": owner,
                            "replicas": states, "status": status})
        self.logger.log("system", "INTEGRITY_CHECK", "-", "-", "-", f"{len(results)} files")
        return results

    def status(self):
        online = self.sessions.online()
        clients = [{
            "clientId": rec.get("clientId"),
            "username": rec.get("username"),
            "userId": rec.get("userId"),
            "loginTime": rec.get("loginTime"),
            "pid": rec.get("pid"),
        } for rec in online.values()]
        files = [{
            "identifier": identifier,
            "owner": owner,
            "replicas": self.storage.replica_states(owner, identifier),
        } for owner, identifier in self.storage.all_files()]
        return {
            "active_clients": clients,
            "max_clients": self.system_config["max_clients"],
            "storage_servers": self.storage.health_report(),
            "files": files,
        }

    def config(self):
        return {
            "storage_server_count": len(self.system_config["storage_servers"]),
            "max_clients": self.system_config["max_clients"],
            "cache_capacity_limit": self.system_config["cache_size"],
            "operation_timeout_seconds": self.system_config["operation_timeout"],
            "max_file_size_bytes": self.system_config["max_file_size"],
        }

    def init_system(self):
        ensure_layout()
        ensure_config_files()
        return "System initialized."

    def cleanup(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_layout()
        ensure_config_files()
        return "System cleaned up. Configuration preserved."
