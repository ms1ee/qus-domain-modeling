"""Proxy server: authentication, permission enforcement, concurrency control,
queueing and coordination with the storage servers."""
import os
import shutil
import time

from distributed_fs.config import ensure_default_config, load_system_config, load_users
from distributed_fs.filelock import FileLock, ResourceLock, is_locked
from distributed_fs.logger import log_operation
from distributed_fs.paths import (CLIENTS_DIR, LOGS_DIR, PERMISSIONS_FILE, PERMISSIONS_LOCK_FILE,
                                  QUEUE_LOCK_FILE, SERVERS_DIR, ensure_base_dirs,
                                  lock_file_path, queue_file_path)
from distributed_fs.permissions import PermissionStore, check_access
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster
from distributed_fs.utils import (PERMISSION_LEVELS, FSError, client_id_for_pid, file_id_for,
                                  now_iso, read_json, validate_name, write_json)

SYSTEM_USER = "system"


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_default_config()
        system = load_system_config()
        self._users = load_users()
        servers = [str(s) for s in system["storage_servers"]]
        self.system_config = {
            "storage_servers": servers,
            "max_clients": int(system["max_clients"]),
            "cache_size": int(system["cache_capacity"]),
            "operation_timeout": int(system["operation_timeout"]),
            "max_file_size": int(system["max_file_size"]),
        }
        self._sessions = SessionManager(self.system_config["max_clients"])
        self._permissions = PermissionStore(PERMISSIONS_FILE, PERMISSIONS_LOCK_FILE)
        self._cluster = StorageCluster(servers)
        self._cluster.ensure_all_dirs()

    # ----------------------------------------------------------- internals
    def _session(self, session_id):
        record = self._sessions.get_session(session_id) if session_id else None
        if record is None:
            raise FSError("Not logged in. Please login first.")
        return record

    def _maintain(self):
        """Run fault detection and recovery before serving an operation."""
        timeout = self.system_config["operation_timeout"]
        skip = lambda fid: is_locked(lock_file_path(fid), timeout)  # noqa: E731
        for message in self._cluster.ensure_redundancy(skip=skip):
            log_operation(SYSTEM_USER, "REPLICA_RECOVERY", "-", message)

    def _resolve(self, username, file_name):
        """Own file first, otherwise another user's file with the same name."""
        matches = [m for m in self._cluster.scan_files().values() if m["name"] == file_name]
        for meta in matches:
            if meta["owner"] == username:
                return meta
        if matches:
            return sorted(matches, key=lambda m: m["owner"])[0]
        return None

    def _level_of(self, meta):
        return self._permissions.get_level(meta["file_id"]) or "private"

    def _verify(self, username, meta, operation):
        level = self._level_of(meta)
        allowed = check_access(username, meta["owner"], level, operation)
        verification = "GRANTED" if allowed else "DENIED"
        log_operation(username, f"PERMISSION_CHECK({operation})", meta["file_id"],
                      "ALLOWED" if allowed else "DENIED", level, verification)
        if not allowed:
            raise FSError("Permission denied.")
        return level

    def _describe(self, meta, level):
        owner, name = meta["owner"], meta["name"]
        return {
            "file_id": meta["file_id"],
            "name": name,
            "owner": owner,
            "permission": level,
            "size": meta.get("size", 0),
            "created": meta.get("created", "-"),
            "replicas": self._cluster.replica_status(owner, name),
        }

    def _queue_append(self, file_id, entry):
        with FileLock(QUEUE_LOCK_FILE):
            path = queue_file_path(file_id)
            entries = read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            entries.append(entry)
            write_json(path, entries)

    def _queue_set_status(self, file_id, request_id, status):
        with FileLock(QUEUE_LOCK_FILE):
            path = queue_file_path(file_id)
            entries = read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            for entry in entries:
                if entry.get("request_id") == request_id:
                    entry["status"] = status
            write_json(path, entries)

    def _with_file_lock(self, file_id, record, operation, action):
        """Serialize writers of the same file; record the operation in its queue file."""
        username = record["username"]
        client_id = record["client_id"]
        lock = ResourceLock(lock_file_path(file_id), owner=client_id,
                            timeout=self.system_config["operation_timeout"])
        if not lock.acquire():
            log_operation(username, operation, file_id, "BUSY")
            raise FSError("File is being written by another process. Please retry later.")
        request_id = f"{client_id}-{time.time_ns()}"
        try:
            self._queue_append(file_id, {
                "request_id": request_id,
                "client_id": client_id,
                "request_timestamp": now_iso(),
                "operation": operation,
                "status": "running",
            })
            try:
                result = action()
            except Exception:
                self._queue_set_status(file_id, request_id, "failed")
                raise
            self._queue_set_status(file_id, request_id, "done")
            return result
        finally:
            lock.release()

    # ------------------------------------------------------- authentication
    def login(self, username, password):
        if username not in self._users:
            log_operation(username, "LOGIN_FAILED", "-", "USER_NOT_FOUND")
            raise FSError("User not found.")
        if self._users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "INVALID_PASSWORD")
            raise FSError("Invalid password.")
        pid = os.getpid()
        try:
            session_id = self._sessions.create_session(username, client_id_for_pid(pid), pid)
        except FSError:
            log_operation(username, "LOGIN_FAILED", "-", "MAX_CLIENTS_REACHED")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        record = self._session(session_id)
        self._sessions.remove_session(session_id)
        log_operation(record["username"], "LOGOUT", "-", "SUCCESS")
        return "Logged out."

    # ------------------------------------------------------ file operations
    def create_file(self, session_id, file_name, permission="private"):
        record = self._session(session_id)
        username = record["username"]
        validate_name(file_name)
        level = (permission or "private").lower()
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        self._maintain()
        if self._cluster.load_meta(username, file_name) is not None:
            raise FSError("File already exists.")
        fid = file_id_for(username, file_name)

        def action():
            self._cluster.write_replicas(username, file_name, "")
            self._permissions.set_level(fid, level)

        self._with_file_lock(fid, record, "CREATE_FILE", action)
        log_operation(username, "CREATE_FILE", fid, "SUCCESS", level, "GRANTED")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        record = self._session(session_id)
        username = record["username"]
        validate_name(file_name)
        self._maintain()
        meta = self._resolve(username, file_name)
        if meta is None:
            log_operation(username, "READ_FILE", file_name, "FAILED")
            raise FSError("File not found.")
        level = self._verify(username, meta, "read")
        content = self._cluster.read_content(meta["owner"], meta["name"])
        log_operation(username, "READ_FILE", meta["file_id"], "SUCCESS", level, "GRANTED")
        return content

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        username = record["username"]
        validate_name(file_name)
        max_size = self.system_config["max_file_size"]
        if len(content.encode("utf-8")) > max_size:
            raise FSError(f"File exceeds the maximum size of {max_size // 1024}KB.")
        self._maintain()
        meta = self._resolve(username, file_name)
        if meta is None:
            log_operation(username, "WRITE_FILE", file_name, "FAILED")
            raise FSError("File not found. Create it first.")
        level = self._verify(username, meta, "write")
        owner, name, fid = meta["owner"], meta["name"], meta["file_id"]

        def action():
            self._cluster.write_replicas(owner, name, content, created=meta.get("created"))

        self._with_file_lock(fid, record, "WRITE_FILE", action)
        log_operation(username, "WRITE_FILE", fid, "SUCCESS", level, "GRANTED")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        username = record["username"]
        validate_name(file_name)
        self._maintain()
        meta = self._resolve(username, file_name)
        if meta is None:
            log_operation(username, "DELETE_FILE", file_name, "FAILED")
            raise FSError("File not found.")
        level = self._verify(username, meta, "delete")
        owner, name, fid = meta["owner"], meta["name"], meta["file_id"]

        def action():
            self._cluster.delete_replicas(owner, name)
            self._permissions.remove(fid)

        self._with_file_lock(fid, record, "DELETE_FILE", action)
        log_operation(username, "DELETE_FILE", fid, "SUCCESS", level, "GRANTED")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        record = self._session(session_id)
        username = record["username"]
        self._maintain()
        needle = keyword.lower()
        results = []
        for meta in self._cluster.scan_files().values():
            if needle not in meta["name"].lower():
                continue
            level = self._level_of(meta)
            if check_access(username, meta["owner"], level, "read"):
                results.append(self._describe(meta, level))
        results.sort(key=lambda r: (r["name"], r["owner"]))
        log_operation(username, "SEARCH_FILES", keyword, f"{len(results)} match(es)")
        return results

    def list_files(self, session_id, owner=None):
        record = self._session(session_id)
        username = record["username"]
        target = owner or username
        if target not in self._users:
            raise FSError(f"Unknown user: {target}.")
        self._maintain()
        results = []
        for meta in self._cluster.scan_files().values():
            if meta["owner"] != target:
                continue
            level = self._level_of(meta)
            if check_access(username, meta["owner"], level, "read"):
                results.append(self._describe(meta, level))
        results.sort(key=lambda r: r["name"])
        log_operation(username, "LIST_FILES", target, f"{len(results)} file(s)")
        return results

    # ---------------------------------------------------- system operations
    def integrity_check(self):
        self._maintain()
        results = []
        for fid, meta in sorted(self._cluster.scan_files().items()):
            states = self._cluster.replica_status(meta["owner"], meta["name"])
            consistent = bool(states) and all(v == "consistent" for v in states.values())
            results.append({
                "file_id": fid,
                "name": meta["name"],
                "owner": meta["owner"],
                "status": "CONSISTENT" if consistent else "INCONSISTENT",
                "replicas": states,
            })
        log_operation(SYSTEM_USER, "INTEGRITY_CHECK", "-", f"{len(results)} file(s) checked")
        return results

    def status(self):
        sessions = self._sessions.active_sessions()
        health = self._cluster.health_report()
        distribution = self._cluster.distribution()
        servers = []
        file_map = {}
        for sid in self.system_config["storage_servers"]:
            fids = distribution.get(sid, [])
            servers.append({
                "server_id": sid,
                "status": health.get(sid, "unavailable"),
                "file_count": len(fids),
            })
            for fid in fids:
                file_map.setdefault(fid, []).append(sid)
        files = [{"file_id": fid, "replicas": sorted(sids)}
                 for fid, sids in sorted(file_map.items())]
        return {
            "active_sessions": [
                {"username": s["username"], "client_id": s["client_id"],
                 "login_status": s["login_status"], "login_time": s["login_time"]}
                for s in sessions
            ],
            "max_clients": self.system_config["max_clients"],
            "servers": servers,
            "files": files,
        }

    def config(self):
        return {
            "storage_server_count": len(self.system_config["storage_servers"]),
            "max_clients": self.system_config["max_clients"],
            "cache_capacity": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def initialize(self):
        ensure_base_dirs()
        ensure_default_config()
        self._cluster.ensure_all_dirs()
        return "System initialized."

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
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
        ensure_base_dirs()
        self._cluster.ensure_all_dirs()
        return "System cleaned up. Configuration files were preserved."
