"""Proxy server: coordinates sessions, permissions, caching-independent file
operations, replication and recovery between clients and storage servers."""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs import paths
from distributed_fs.config import (
    ensure_config,
    load_json,
    load_system_config,
    load_users,
    save_json,
)
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.op_queue import complete_operation, enqueue_operation
from distributed_fs.permissions import (
    check_access,
    is_allowed,
    is_valid_level,
    load_permissions,
    save_permissions,
)
from distributed_fs.session import SessionStore
from distributed_fs.storage import StorageManager, checksum

MAX_NAME_LENGTH = 255


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_config()
        self.system_config = load_system_config()
        paths.ensure_dirs(self.system_config["storage_servers"])
        self._timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionStore(int(self.system_config["max_clients"]), self._timeout)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise FSError("Not logged in. Use the login command first.")
        record = self.sessions.get(session_id)
        if record is None:
            raise FSError("Session is not valid. Please login again.")
        return record

    @contextmanager
    def _operation(self, session_id, operation, target):
        """Queue the operation in temp/, log failures, and mark the queue entry."""
        record = self._session(session_id)
        user = record["username"]
        queue_path = enqueue_operation(record["client_id"], operation, target, user)
        status = "failed"
        try:
            yield user
            status = "done"
        except FSError as exc:
            log_operation(user, operation, target, "FAILURE", str(exc))
            raise
        finally:
            complete_operation(queue_path, status)

    def _meta_load(self):
        return load_json(paths.METADATA_FILE, {})

    def _meta_save(self, meta):
        save_json(paths.METADATA_FILE, meta)

    def _meta_lock(self):
        return FileLock("metadata", self._timeout)

    def _file_lock(self, file_id):
        return FileLock(f"file_{file_id}", self._timeout)

    @staticmethod
    def _validate_name(name):
        if (
            not name
            or name in (".", "..")
            or "/" in name
            or "\\" in name
            or len(name) > MAX_NAME_LENGTH
        ):
            raise FSError("Invalid file name.")

    @staticmethod
    def _resolve(user, file_name, meta):
        """Current user's file first, otherwise another user's file of that name."""
        own = f"{user}_{file_name}"
        if own in meta:
            return own
        for file_id in sorted(meta):
            if meta[file_id].get("file_name") == file_name:
                return file_id
        return None

    def _check(self, user, file_id, entry, operation):
        level = load_permissions().get(file_id, "private")
        check_access(user, entry["owner"], level, operation, file_id)
        return level

    def _resolve_or_fail(self, user, file_name, meta):
        file_id = self._resolve(user, file_name, meta)
        if file_id is None:
            raise FSError("File not found.")
        return file_id

    def _read_content(self, file_id, entry):
        statuses, good = self.storage.inspect(entry["owner"], file_id, entry["checksum"])
        if good is None:
            raise FSError("File data is unavailable on all storage servers.")
        if any(state in ("missing", "corrupt") for state in statuses.values()):
            lock = self._file_lock(file_id)
            if lock.try_acquire():
                try:
                    repaired = self.storage.repair(entry["owner"], file_id, statuses, good)
                finally:
                    lock.release()
                if repaired:
                    log_operation("system", "RECOVER_FILE", file_id, "SUCCESS",
                                  f"restored_on={','.join(repaired)}")
        return good

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        users = load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username or "-", "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session = self.sessions.login(username, os.getpid())
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", session["client_id"], "SUCCESS",
                      f"session={session['session_id']}")
        return session["session_id"]

    def logout(self, session_id):
        record = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(record["username"], "LOGOUT", record["client_id"], "SUCCESS", "")
        return "Logged out successfully."

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        with self._operation(session_id, "CREATE_FILE", file_name) as user:
            self._validate_name(file_name)
            if not is_valid_level(permission):
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            file_id = f"{user}_{file_name}"
            with self._meta_lock():
                meta = self._meta_load()
                if file_id in meta:
                    raise FSError("File already exists.")
                content = ""
                written = self.storage.write_replicas(user, file_id, content)
                meta[file_id] = {
                    "file_id": file_id,
                    "owner": user,
                    "file_name": file_name,
                    "created": _now(),
                    "modified": _now(),
                    "size": 0,
                    "checksum": checksum(content),
                    "replicas": list(self.storage.servers),
                }
                perms = load_permissions()
                perms[file_id] = permission
                save_permissions(perms)
                self._meta_save(meta)
            log_operation(user, "CREATE_FILE", file_id, "SUCCESS",
                          f"permission={permission} servers={','.join(written)}")
            return "File created successfully."

    def read_file(self, session_id, file_name):
        with self._operation(session_id, "READ_FILE", file_name) as user:
            meta = self._meta_load()
            file_id = self._resolve_or_fail(user, file_name, meta)
            entry = meta[file_id]
            self._check(user, file_id, entry, "read")
            content = self._read_content(file_id, entry)
            log_operation(user, "READ_FILE", file_id, "SUCCESS", f"owner={entry['owner']}")
            return content

    def write_file(self, session_id, file_name, content):
        if content is None:
            content = ""
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        with self._operation(session_id, "WRITE_FILE", file_name) as user:
            meta = self._meta_load()
            file_id = self._resolve_or_fail(user, file_name, meta)
            self._check(user, file_id, meta[file_id], "write")
            lock = self._file_lock(file_id)
            if not lock.try_acquire():
                raise FSError("File is being written by another process, please retry later.")
            try:
                with self._meta_lock():
                    meta = self._meta_load()
                    entry = meta.get(file_id)
                    if entry is None:
                        raise FSError("File not found.")
                    written = self.storage.write_replicas(entry["owner"], file_id, content)
                    entry["checksum"] = checksum(content)
                    entry["size"] = size
                    entry["modified"] = _now()
                    self._meta_save(meta)
            finally:
                lock.release()
            log_operation(user, "WRITE_FILE", file_id, "SUCCESS",
                          f"size={size} servers={','.join(written)}")
            return "File written successfully."

    def delete_file(self, session_id, file_name):
        with self._operation(session_id, "DELETE_FILE", file_name) as user:
            meta = self._meta_load()
            file_id = self._resolve_or_fail(user, file_name, meta)
            entry = meta[file_id]
            self._check(user, file_id, entry, "delete")
            lock = self._file_lock(file_id)
            if not lock.try_acquire():
                raise FSError("File is being written by another process, please retry later.")
            try:
                with self._meta_lock():
                    meta = self._meta_load()
                    entry = meta.pop(file_id, None)
                    if entry is None:
                        raise FSError("File not found.")
                    self.storage.remove_replicas(entry["owner"], file_id)
                    perms = load_permissions()
                    perms.pop(file_id, None)
                    save_permissions(perms)
                    self._meta_save(meta)
            finally:
                lock.release()
            log_operation(user, "DELETE_FILE", file_id, "SUCCESS", "")
            return "File deleted successfully."

    def file_checksum(self, session_id, file_name):
        """Return the current checksum of a file (used by clients to validate cache)."""
        record = self._session(session_id)
        user = record["username"]
        meta = self._meta_load()
        file_id = self._resolve_or_fail(user, file_name, meta)
        entry = meta[file_id]
        self._check(user, file_id, entry, "read")
        return entry["checksum"]

    def file_info(self, session_id, file_name):
        with self._operation(session_id, "FILE_INFO", file_name) as user:
            meta = self._meta_load()
            file_id = self._resolve_or_fail(user, file_name, meta)
            entry = meta[file_id]
            level = self._check(user, file_id, entry, "read")
            info = dict(entry)
            info["permission"] = level
            info["distribution"] = self.storage.presence(entry["owner"], file_id)
            return info

    def search_files(self, session_id, keyword):
        record = self._session(session_id)
        user = record["username"]
        keyword = (keyword or "").lower()
        meta = self._meta_load()
        locations = {}
        for server in self.storage.available_servers():
            root = paths.server_root(server)
            try:
                owners = sorted(os.listdir(root))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for name in names:
                    if name.endswith(".tmp") or keyword not in name.lower():
                        continue
                    locations.setdefault(name, set()).add(server)
        results = []
        for file_id in sorted(locations):
            entry = meta.get(file_id)
            if entry is None:
                continue
            level = load_permissions().get(file_id, "private")
            if not is_allowed(user, entry["owner"], level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "owner": entry["owner"],
                "file_name": entry["file_name"],
                "permission": level,
                "locations": sorted(locations[file_id]),
            })
        log_operation(user, "SEARCH", keyword or "-", "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        record = self._session(session_id)
        user = record["username"]
        owner = owner or user
        meta = self._meta_load()
        perms = load_permissions()
        rows = []
        for file_id in sorted(meta):
            entry = meta[file_id]
            if entry["owner"] != owner:
                continue
            level = perms.get(file_id, "private")
            if not is_allowed(user, entry["owner"], level, "read"):
                continue
            rows.append({
                "file_id": file_id,
                "file_name": entry["file_name"],
                "owner": entry["owner"],
                "permission": level,
                "size": entry.get("size", 0),
                "distribution": self.storage.presence(entry["owner"], file_id),
            })
        return rows

    def integrity_check(self, session_id):
        record = self._session(session_id)
        user = record["username"]
        meta = self._meta_load()
        results = []
        for file_id in sorted(meta):
            entry = meta[file_id]
            statuses, good = self.storage.inspect(entry["owner"], file_id, entry["checksum"])
            repaired = []
            if good is not None and any(s in ("missing", "corrupt") for s in statuses.values()):
                lock = self._file_lock(file_id)
                if lock.try_acquire():
                    try:
                        repaired = self.storage.repair(entry["owner"], file_id, statuses, good)
                        for server in repaired:
                            statuses[server] = "ok"
                    finally:
                        lock.release()
            all_ok = all(state == "ok" for state in statuses.values())
            if good is None:
                result = "lost"
            elif not all_ok:
                result = "degraded"
            elif repaired:
                result = "repaired"
            else:
                result = "consistent"
            results.append({
                "file_id": file_id,
                "file_name": entry["file_name"],
                "statuses": statuses,
                "repaired": repaired,
                "result": result,
            })
        log_operation(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def system_status(self):
        clients = self.sessions.active()
        servers = {}
        for server in self.storage.servers:
            available = self.storage.is_available(server)
            count = 0
            if available:
                root = paths.server_root(server)
                try:
                    for owner in os.listdir(root):
                        owner_dir = os.path.join(root, owner)
                        if os.path.isdir(owner_dir):
                            count += len([n for n in os.listdir(owner_dir) if not n.endswith(".tmp")])
                except OSError:
                    pass
            servers[server] = {"available": available, "files": count}
        files = {}
        for file_id, entry in sorted(self._meta_load().items()):
            files[file_id] = {
                "owner": entry["owner"],
                "file_name": entry["file_name"],
                "distribution": self.storage.presence(entry["owner"], file_id),
            }
        return {"clients": clients, "servers": servers, "files": files}

    def init_system(self):
        ensure_config()
        paths.ensure_dirs(self.storage.servers)
        log_operation("system", "INIT", "-", "SUCCESS", "")
        return "System initialized."

    def cleanup_system(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                target = os.path.join(directory, name)
                try:
                    if os.path.isdir(target) and not os.path.islink(target):
                        shutil.rmtree(target)
                    else:
                        os.remove(target)
                except OSError:
                    pass
        paths.ensure_dirs(self.storage.servers)
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
        return "System cleaned up."
