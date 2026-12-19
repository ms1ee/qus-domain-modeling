"""Proxy server: the single entry point between clients and storage servers."""

import os
import re
import shutil
import time
from contextlib import contextmanager

from distributed_fs import config
from distributed_fs import queue_manager
from distributed_fs.config import DEFAULT_PERMISSION, PERMISSION_LEVELS
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.metadata import (
    load_metadata,
    load_permissions,
    resolve_file,
    update_metadata,
    update_permissions,
)
from distributed_fs.permissions import (
    DELETE,
    READ,
    WRITE,
    check_access,
    is_allowed,
    permission_of,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import CORRUPT, MISSING, OFFLINE, OK, RECOVERED, StorageManager, checksum_of
from distributed_fs.versions import bump_version

BUSY_MESSAGE = "File is being written by another process, please retry later."
FILE_NAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,100}")


def validate_file_name(file_name):
    if (
        not isinstance(file_name, str)
        or not FILE_NAME_PATTERN.fullmatch(file_name)
        or file_name in (".", "..")
    ):
        raise FSError("Invalid file name. Use 1-100 letters, digits, '.', '_' or '-'.")


class Proxy:
    """Proxy server coordinating sessions, permissions, storage and caching."""

    def __init__(self):
        config.ensure_directories()
        config.ensure_default_configs()
        self.system_config = config.load_system_config()
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionManager()

    # ----- helpers -------------------------------------------------------
    @property
    def _timeout(self):
        return float(self.system_config.get("operation_timeout", 30))

    def _user(self, session_id):
        username = self.sessions.get_username(session_id)
        if username is None:
            raise FSError("Please login first.")
        return username

    def _optional_user(self, session_id):
        if not session_id:
            return None
        return self.sessions.get_username(session_id)

    def _file_lock(self, identifier):
        return FileLock(f"file_{identifier}", self._timeout)

    def _resolve(self, username, file_name):
        meta = load_metadata()
        identifier = resolve_file(meta, username, file_name)
        if identifier is None:
            raise FSError("File not found.")
        return identifier, meta[identifier]

    def _authorize(self, username, operation, identifier, owner, level):
        if not check_access(username, operation, identifier, owner, level):
            raise FSError("Permission denied.")

    @contextmanager
    def _operation(self, session_id, username, operation, target):
        """Record an operation queue file and log the operation result."""
        request = queue_manager.create_request(session_id, username, operation, target)
        try:
            yield
        except Exception as exc:
            queue_manager.update_request(request, "failed", str(exc))
            log_operation(username, operation, target, "FAILURE", str(exc))
            raise
        queue_manager.update_request(request, "completed")
        log_operation(username, operation, target, "SUCCESS")

    # ----- session -------------------------------------------------------
    def login(self, username, password):
        users = config.load_users()
        if username not in users or users.get(username) != password:
            log_operation(username, "LOGIN_FAILED", None, "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        session_id = self.sessions.create(username, int(self.system_config["max_clients"]))
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username = self._user(session_id)
        self.sessions.remove(session_id)
        log_operation(username, "LOGOUT", None, "SUCCESS", f"session={session_id}")

    # ----- file operations -----------------------------------------------
    def create_file(self, session_id, file_name, permission):
        username = self._user(session_id)
        with self._operation(session_id, username, "CREATE_FILE", file_name):
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use full, writable, readonly or private.")
            identifier = f"{username}_{file_name}"
            lock = self._file_lock(identifier)
            if not lock.acquire(blocking=False):
                raise FSError(BUSY_MESSAGE)
            try:
                if identifier in load_metadata():
                    raise FSError("File already exists.")
                self.storage.write_replicas(identifier, username, "")
                now = time.strftime("%Y-%m-%d %H:%M:%S")
                entry = {
                    "name": file_name,
                    "owner": username,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": checksum_of(""),
                    "replicas": list(self.storage.servers),
                }
                update_metadata(lambda meta: meta.__setitem__(identifier, entry))
                update_permissions(lambda perms: perms.__setitem__(identifier, permission))
                bump_version(file_name)
            finally:
                lock.release()

    def read_file(self, session_id, file_name):
        username = self._user(session_id)
        with self._operation(session_id, username, "READ_FILE", file_name):
            identifier, entry = self._resolve(username, file_name)
            self._authorize(username, READ, identifier, entry["owner"], permission_of(identifier))
            content, _states = self.storage.read_replicas(
                identifier, entry["owner"], entry.get("checksum")
            )
            if content is None:
                raise FSError("File data is unavailable on all replicas.")
            return content

    def write_file(self, session_id, file_name, content):
        username = self._user(session_id)
        with self._operation(session_id, username, "WRITE_FILE", file_name):
            identifier, entry = self._resolve(username, file_name)
            owner = entry["owner"]
            self._authorize(username, WRITE, identifier, owner, permission_of(identifier))
            size = len(content.encode("utf-8"))
            max_size = int(self.system_config.get("max_file_size", 500 * 1024))
            if size > max_size:
                raise FSError("File exceeds the maximum size limit (500KB).")
            lock = self._file_lock(identifier)
            if not lock.acquire(blocking=False):
                raise FSError(BUSY_MESSAGE)
            try:
                self.storage.write_replicas(identifier, owner, content)
                now = time.strftime("%Y-%m-%d %H:%M:%S")
                checksum = checksum_of(content)

                def _apply(meta):
                    if identifier in meta:
                        meta[identifier].update(
                            {"size": size, "modified": now, "checksum": checksum}
                        )

                update_metadata(_apply)
                bump_version(file_name)
            finally:
                lock.release()

    def delete_file(self, session_id, file_name):
        username = self._user(session_id)
        with self._operation(session_id, username, "DELETE_FILE", file_name):
            identifier, entry = self._resolve(username, file_name)
            owner = entry["owner"]
            self._authorize(username, DELETE, identifier, owner, permission_of(identifier))
            lock = self._file_lock(identifier)
            if not lock.acquire(blocking=False):
                raise FSError(BUSY_MESSAGE)
            try:
                self.storage.delete_replicas(identifier, owner)
                update_metadata(lambda meta: meta.pop(identifier, None))
                update_permissions(lambda perms: perms.pop(identifier, None))
                bump_version(file_name)
            finally:
                lock.release()

    def file_info(self, session_id, file_name):
        username = self._user(session_id)
        with self._operation(session_id, username, "FILE_INFO", file_name):
            identifier, entry = self._resolve(username, file_name)
            level = permission_of(identifier)
            self._authorize(username, READ, identifier, entry["owner"], level)
            return {
                "identifier": identifier,
                "name": entry.get("name"),
                "owner": entry.get("owner"),
                "permission": level,
                "size": entry.get("size", 0),
                "created": entry.get("created"),
                "modified": entry.get("modified"),
                "replicas": self.storage.replica_status(
                    identifier, entry["owner"], entry.get("checksum")
                ),
            }

    def search_files(self, session_id, keyword):
        username = self._user(session_id)
        results = []
        with self._operation(session_id, username, "SEARCH", keyword):
            lowered = keyword.lower()
            meta = load_metadata()
            perms = load_permissions()
            for identifier, info in sorted(self.storage.scan().items()):
                owner = info["owner"]
                name = identifier[len(owner) + 1:] if identifier.startswith(owner + "_") else identifier
                if lowered not in name.lower():
                    continue
                entry = meta.get(identifier)
                level = perms.get(identifier, DEFAULT_PERMISSION)
                readable = entry is not None and is_allowed(READ, username, owner, level)
                results.append(
                    {
                        "identifier": identifier,
                        "name": name,
                        "owner": owner,
                        "servers": list(info["servers"]),
                        "permission": level,
                        "readable": readable,
                    }
                )
        return results

    def list_files(self, session_id, owner=None):
        username = self._user(session_id)
        target_owner = owner or username
        result = []
        with self._operation(session_id, username, "LIST_FILES", target_owner):
            meta = load_metadata()
            perms = load_permissions()
            for identifier in sorted(meta):
                entry = meta[identifier]
                if entry.get("owner") != target_owner:
                    continue
                result.append(
                    {
                        "identifier": identifier,
                        "name": entry.get("name"),
                        "owner": target_owner,
                        "permission": perms.get(identifier, DEFAULT_PERMISSION),
                        "size": entry.get("size", 0),
                        "replicas": self.storage.replica_status(
                            identifier, target_owner, entry.get("checksum")
                        ),
                    }
                )
        return result

    def integrity_check(self, session_id=None):
        username = self._optional_user(session_id)
        results = []
        with self._operation(session_id, username, "INTEGRITY_CHECK", "*"):
            meta = load_metadata()
            for identifier in sorted(meta):
                entry = meta[identifier]
                content, states = self.storage.read_replicas(
                    identifier, entry["owner"], entry.get("checksum")
                )
                values = set(states.values())
                if content is None:
                    status = "UNRECOVERABLE"
                elif OFFLINE in values or MISSING in values or CORRUPT in values:
                    status = "DEGRADED"
                elif RECOVERED in values:
                    status = "RECOVERED"
                else:
                    status = "CONSISTENT"
                results.append(
                    {
                        "identifier": identifier,
                        "name": entry.get("name"),
                        "owner": entry.get("owner"),
                        "replicas": states,
                        "status": status,
                        "consistent": status in ("CONSISTENT", "RECOVERED"),
                    }
                )
        return results

    def status(self, session_id=None):
        server_states = self.storage.server_status()
        counts = {server: 0 for server in self.storage.servers}
        distribution = []
        meta = load_metadata()
        for identifier in sorted(meta):
            entry = meta[identifier]
            replicas = self.storage.replica_status(
                identifier, entry.get("owner", ""), entry.get("checksum")
            )
            for server, state in replicas.items():
                if state == OK:
                    counts[server] += 1
            distribution.append(
                {"identifier": identifier, "owner": entry.get("owner"), "replicas": replicas}
            )
        return {
            "clients": self.sessions.list_active(),
            "servers": {
                server: {"status": server_states[server], "files": counts[server]}
                for server in self.storage.servers
            },
            "distribution": distribution,
        }

    def get_config(self):
        return dict(self.system_config)

    # ----- system management ---------------------------------------------
    def init_system(self):
        config.ensure_directories()
        config.ensure_default_configs()
        log_operation(None, "SYSTEM_INIT", None, "SUCCESS")

    def cleanup_system(self):
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        config.ensure_directories()
