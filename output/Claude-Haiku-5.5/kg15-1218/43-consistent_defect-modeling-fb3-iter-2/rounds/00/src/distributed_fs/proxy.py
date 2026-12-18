"""Proxy server: authentication, sessions, permissions and file operations."""

import datetime
import os
import re
import shutil
import time

from distributed_fs import config, logger
from distributed_fs.auth import UserStore
from distributed_fs.errors import FSError, LockBusyError
from distributed_fs.locking import (FileLock, record_queue_entry, release_own_locks,
                                    update_queue_entry)
from distributed_fs.permissions import PermissionStore, is_allowed, normalize_level
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import MetadataStore, StorageCluster, checksum

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
BUSY_MESSAGE = "File is being written by another process. Please retry later."
READ_RETRIES = 5
READ_RETRY_DELAY = 0.1


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def file_id_for(owner, base_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return "%s_%s" % (owner, base_name)


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass


class Proxy(object):
    """The proxy server. Clients talk to it through its public methods."""

    def __init__(self):
        config.ensure_directories()
        config.ensure_default_configs()
        self.system_config = self._load_system_config()
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.users = UserStore()
        self.sessions = SessionStore(max_clients=int(self.system_config["max_clients"]))
        self.permissions = PermissionStore()
        self.metadata = MetadataStore(timeout=self.operation_timeout)
        self.storage = StorageCluster(replica_count=int(self.system_config["replica_count"]))

    @staticmethod
    def _load_system_config():
        merged = dict(config.DEFAULT_SYSTEM)
        stored = config.read_json(config.SYSTEM_FILE, {})
        if isinstance(stored, dict):
            merged.update(stored)
        return merged

    # ----- helpers -------------------------------------------------------

    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Session is no longer valid. Please login again.")
        return session

    @staticmethod
    def _validate_base(name):
        if not name or not NAME_PATTERN.match(name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' "
                          "(max 64 characters).")
        return name

    @staticmethod
    def _record(owner, base, content, created_at, updated_at):
        return {
            "file_id": file_id_for(owner, base),
            "owner": owner,
            "file_name": base,
            "size": len(content.encode("utf-8")),
            "checksum": checksum(content),
            "created_at": created_at,
            "updated_at": updated_at,
        }

    @staticmethod
    def _describe(file_id, meta, level, placements):
        return {
            "file_id": file_id,
            "file_name": meta.get("file_name", ""),
            "owner": meta.get("owner", ""),
            "permission": level,
            "size": meta.get("size", 0),
            "created_at": meta.get("created_at", "-"),
            "servers": placements.get(file_id, []),
        }

    def _visible_files(self, user, owner_filter=None, keyword=None):
        placements = self.storage.scan_files()
        results = []
        for fid, meta in sorted(self.metadata.all().items()):
            owner = meta.get("owner", "")
            if owner_filter is not None and owner != owner_filter:
                continue
            if keyword is not None and keyword not in meta.get("file_name", "").lower():
                continue
            level = self.permissions.get(fid)
            if owner != user and not is_allowed(user, owner, level, "read"):
                continue
            results.append(self._describe(fid, meta, level, placements))
        return results

    def _run_locked(self, file_id, client_id, operation, action):
        """Run a mutating action under the file lock, recording queue status."""
        index = record_queue_entry(file_id, client_id, operation, self.operation_timeout)
        try:
            with FileLock(file_id, wait=1.0, timeout=self.operation_timeout,
                          busy_message=BUSY_MESSAGE):
                result = action()
        except LockBusyError:
            update_queue_entry(file_id, index, "rejected", self.operation_timeout)
            raise FSError(BUSY_MESSAGE)
        except Exception:
            update_queue_entry(file_id, index, "failed", self.operation_timeout)
            raise
        update_queue_entry(file_id, index, "completed", self.operation_timeout)
        return result

    # ----- sessions ------------------------------------------------------

    def login(self, username, password, client_id=None):
        """Authenticate and create a session; returns the session ID."""
        client_id = client_id or ("client_%d" % os.getpid())
        try:
            user = self.users.authenticate(username, password)
            session_id = self.sessions.add(user, client_id)
        except FSError as exc:
            logger.log_operation(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        logger.log_operation(user, "LOGIN_SUCCESS", "-", "SUCCESS",
                             "session=%s client=%s" % (session_id, client_id))
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            return
        self.sessions.remove(session_id)
        release_own_locks()
        logger.log_operation(session.get("username"), "LOGOUT", "-", "SUCCESS",
                             "session=%s" % session_id)

    # ----- name resolution and permissions --------------------------------

    def resolve_name(self, session_id, file_name):
        """Return (owner, base_name) for a file visible from the session.

        A plain name refers to the current user's file first, then to another
        user's file of that name. The form "<name>@<owner>" is explicit.
        """
        session = self._session(session_id)
        user = session["username"]
        if "@" in file_name:
            base, owner = file_name.rsplit("@", 1)
            self._validate_base(base)
            if not self.users.exists(owner) or self.metadata.get(file_id_for(owner, base)) is None:
                raise FSError("File not found.")
            return owner, base
        base = self._validate_base(file_name)
        candidates = [user] + [name for name in self.users.usernames() if name != user]
        for owner in candidates:
            if self.metadata.get(file_id_for(owner, base)) is not None:
                return owner, base
        raise FSError("File not found.")

    def check_access(self, session_id, file_name, operation):
        """Verify permission for an operation; returns (owner, base_name)."""
        session = self._session(session_id)
        user = session["username"]
        owner, base = self.resolve_name(session_id, file_name)
        fid = file_id_for(owner, base)
        level = self.permissions.get(fid)
        granted = is_allowed(user, owner, level, operation)
        logger.log_permission_check(user, operation, fid, level, granted)
        if not granted:
            raise FSError("Permission denied.")
        return owner, base

    # ----- file operations ------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        base = self._validate_base(file_name)
        level = normalize_level(permission)
        fid = file_id_for(user, base)
        try:
            if self.metadata.get(fid) is not None:
                raise FSError("File already exists.")

            def action():
                self.storage.write_file(fid, user, "")
                now = _now()
                self.metadata.set(fid, self._record(user, base, "", now, now))
                self.permissions.set(fid, level)

            self._run_locked(fid, session["client_id"], "CREATE_FILE", action)
        except FSError as exc:
            logger.log_operation(user, "CREATE_FILE", fid, "FAILURE", str(exc))
            raise
        logger.log_operation(user, "CREATE_FILE", fid, "SUCCESS", "permission=%s" % level)
        return fid

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        owner, base = self.check_access(session_id, file_name, "read")
        fid = file_id_for(owner, base)
        content = None
        last_error = None
        for _ in range(READ_RETRIES):
            meta = self.metadata.get(fid)
            expected = meta.get("checksum") if meta else None
            try:
                content = self.storage.read_file(fid, owner, expected)
                break
            except FSError as exc:
                last_error = exc
                time.sleep(READ_RETRY_DELAY)
        if content is None:
            logger.log_operation(user, "READ_FILE", fid, "FAILURE", str(last_error))
            raise last_error
        logger.log_operation(user, "READ_FILE", fid, "SUCCESS",
                             "size=%d" % len(content.encode("utf-8")))
        return content

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        if len(content.encode("utf-8")) > self.max_file_size:
            raise FSError("File exceeds the maximum size of 500KB.")
        owner, base = self.check_access(session_id, file_name, "write")
        fid = file_id_for(owner, base)
        try:
            def action():
                self.storage.write_file(fid, owner, content)
                existing = self.metadata.get(fid) or {}
                now = _now()
                created = existing.get("created_at", now)
                self.metadata.set(fid, self._record(owner, base, content, created, now))

            self._run_locked(fid, session["client_id"], "WRITE_FILE", action)
        except FSError as exc:
            logger.log_operation(user, "WRITE_FILE", fid, "FAILURE", str(exc))
            raise
        logger.log_operation(user, "WRITE_FILE", fid, "SUCCESS",
                             "size=%d" % len(content.encode("utf-8")))

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        owner, base = self.check_access(session_id, file_name, "delete")
        fid = file_id_for(owner, base)
        try:
            def action():
                self.storage.delete_file(fid, owner)
                self.metadata.remove(fid)
                self.permissions.remove(fid)

            self._run_locked(fid, session["client_id"], "DELETE_FILE", action)
        except FSError as exc:
            logger.log_operation(user, "DELETE_FILE", fid, "FAILURE", str(exc))
            raise
        logger.log_operation(user, "DELETE_FILE", fid, "SUCCESS", "")

    def list_files(self, session_id, owner=None):
        user = self._session(session_id)["username"]
        target = owner or user
        if not self.users.exists(target):
            raise FSError("Unknown user: %s" % target)
        results = self._visible_files(user, owner_filter=target)
        logger.log_operation(user, "LIST_FILES", target, "SUCCESS", "count=%d" % len(results))
        return results

    def search_files(self, session_id, keyword):
        user = self._session(session_id)["username"]
        results = self._visible_files(user, keyword=keyword.lower())
        logger.log_operation(user, "SEARCH_FILES", keyword, "SUCCESS",
                             "count=%d" % len(results))
        return results

    # ----- system operations ----------------------------------------------

    def integrity_check(self, session_id=None):
        user = "system"
        if session_id is not None:
            user = self._session(session_id)["username"]
        placements = self.storage.scan_files()
        metadata = self.metadata.all()
        results = []
        for fid, meta in sorted(metadata.items()):
            result = self.storage.check_integrity(fid, meta.get("owner", ""), meta.get("checksum"))
            result["exists"] = True
            results.append(result)
        for fid in sorted(set(placements) - set(metadata)):
            results.append({
                "file_id": fid,
                "owner": "-",
                "replicas": {name: "orphan" for name in placements[fid]},
                "consistent": False,
                "recovered": [],
                "exists": False,
            })
        logger.log_operation(user, "INTEGRITY_CHECK", "-", "SUCCESS", "files=%d" % len(results))
        return results

    def status(self):
        sessions = self.sessions.active()
        return {
            "active_sessions": len(sessions),
            "max_clients": self.sessions.max_clients,
            "sessions": [{"username": s.get("username"), "client_id": s.get("client_id")}
                         for s in sessions],
            "servers": self.storage.health_report(),
            "files": self.storage.scan_files(),
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }

    def init_system(self):
        config.ensure_directories()
        config.ensure_default_configs()
        self.storage.ensure_servers()
        logger.log_operation("system", "INIT_SYSTEM", "-", "SUCCESS")

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/); keep config/."""
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            _clear_directory(directory)
        config.ensure_directories()
        config.ensure_default_configs()
        logger.log_operation("system", "CLEANUP_SYSTEM", "-", "SUCCESS")
