"""Proxy server: the single gateway between clients and storage servers.

It handles authentication, sessions, permission checks, locking, operation
queues, replication, cache invalidation, integrity checks and logging.
"""
import os
import re
import shutil
from datetime import datetime

from .config import authenticate, ensure_config_files, load_system_config, load_users
from .errors import BUSY_MESSAGE, FSError, FileBusyError, PermissionDeniedError
from .jsonio import read_json, write_json
from .locks import FileLock, OperationQueue
from .logger import log_event
from .paths import (CLIENTS_DIR, LOGS_DIR, PERMISSIONS_FILE, SERVERS_DIR, SRC_DIR,
                    TEMP_DIR, client_cache_dir, ensure_dirs)
from .permissions import OP_DELETE, OP_READ, OP_WRITE, is_allowed, normalize_level
from .sessions import SessionStore
from .storage import StorageCluster, sha256_hex

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


class Proxy:
    def __init__(self):
        ensure_dirs()
        ensure_config_files()
        cfg = load_system_config()
        self.system_config = {
            "cache_size": int(cfg["cache_size"]),
            "max_clients": int(cfg["max_clients"]),
            "operation_timeout": int(cfg["operation_timeout"]),
            "max_file_size": int(cfg["max_file_size"]),
            "storage_servers": list(cfg["storage_servers"]),
            "base_dir": SRC_DIR,
        }
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionStore(timeout=self.system_config["operation_timeout"])
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ helpers
    def _file_lock(self, file_id):
        return FileLock(os.path.join(TEMP_DIR, f"{file_id}.lock"),
                        self.system_config["operation_timeout"])

    def _index_lock(self):
        return FileLock(os.path.join(TEMP_DIR, "permissions.lock"),
                        self.system_config["operation_timeout"])

    def _load_index(self):
        data = read_json(PERMISSIONS_FILE, {})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def _save_index(self, files):
        write_json(PERMISSIONS_FILE, {"files": files})

    def _update_index(self, mutate):
        lock = self._index_lock()
        if not lock.acquire(wait_seconds=10.0, owner="index"):
            raise FileBusyError("System is busy, please retry later.")
        try:
            files = self._load_index()
            result = mutate(files)
            self._save_index(files)
            return result
        finally:
            lock.release()

    def _session(self, session_id):
        if not session_id:
            raise FSError("Please log in first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Session is invalid or has expired. Please log in again.")
        return session

    @staticmethod
    def _check_name(file_name):
        if not isinstance(file_name, str) or not _NAME_RE.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")

    def _resolve(self, username, file_name):
        """Own file first, otherwise another user's file with the same name."""
        files = self._load_index()
        own = f"{username}_{file_name}"
        if own in files and files[own].get("owner") == username:
            return own, files[own]
        others = sorted(fid for fid, meta in files.items() if meta.get("name") == file_name)
        if others:
            return others[0], files[others[0]]
        raise FSError("File not found.")

    def _authorize(self, username, file_name, operation):
        fid, meta = self._resolve(username, file_name)
        is_owner = meta.get("owner") == username
        level = meta.get("level", "private")
        granted = is_allowed(level, is_owner, operation)
        log_event(username, "PERMISSION_CHECK", fid, level,
                  "granted" if granted else "denied", operation)
        if not granted:
            raise PermissionDeniedError("Permission denied.")
        return fid, meta

    def _run_exclusive(self, file_id, client_id, operation, func):
        """Run func while holding the per-file lock and recording the queue entry."""
        lock = self._file_lock(file_id)
        if not lock.acquire():
            raise FileBusyError(BUSY_MESSAGE)
        try:
            seq = self.queue.record(file_id, client_id, operation)
            try:
                result = func()
            except Exception:
                self.queue.complete(file_id, seq, status="failed")
                raise
            self.queue.complete(file_id, seq, status="completed")
            return result
        finally:
            lock.release()

    def _invalidate_caches(self, file_name):
        """Remove a file from every client cache so stale copies are never served."""
        if not os.path.isdir(CLIENTS_DIR):
            return
        for entry in os.listdir(CLIENTS_DIR):
            path = os.path.join(CLIENTS_DIR, entry, "cache", file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    # ------------------------------------------------------------ sessions
    def login(self, username, password, client_id):
        try:
            authenticate(username, password)
        except FSError as exc:
            log_event(username or "-", "LOGIN_FAILED", "-", result=str(exc))
            raise
        session = self.sessions.add(client_id, username, self.system_config["max_clients"])
        log_event(username, "LOGIN_SUCCESS", "-", result="success")
        return session["session_id"]

    def logout(self, session_id):
        session = self.sessions.remove(session_id)
        if session is None:
            return False
        log_event(session.get("username", "-"), "LOGOUT", "-", result="success")
        return True

    # ------------------------------------------------------------ file ops
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        self._check_name(file_name)
        level = normalize_level(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, private or shared.")
        fid = f"{user}_{file_name}"
        log_event(user, "PERMISSION_CHECK", fid, level, "granted", "create")

        def do():
            def mutate(files):
                if fid in files:
                    raise FSError("File already exists.")
                self.storage.write_replicas(user, fid, b"")
                files[fid] = {
                    "owner": user,
                    "name": file_name,
                    "level": level,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                    "size": 0,
                    "sha256": sha256_hex(b""),
                }
            self._update_index(mutate)

        self._run_exclusive(fid, session["client_id"], "CREATE_FILE", do)
        self._invalidate_caches(file_name)
        log_event(user, "CREATE_FILE", fid, level, "granted", "success")
        return fid

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        fid, meta = self._authorize(user, file_name, OP_READ)
        data = self.storage.read_content(meta["owner"], fid, meta.get("sha256"))
        log_event(user, "READ_FILE", fid, meta.get("level"), "granted", "success")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        if not isinstance(content, str):
            content = str(content)
        data = content.encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise FSError("File exceeds the maximum size of 500KB.")
        fid, meta = self._authorize(user, file_name, OP_WRITE)
        digest = sha256_hex(data)

        def do():
            def mutate(files):
                if fid not in files:
                    raise FSError("File not found.")
                self.storage.write_replicas(files[fid]["owner"], fid, data)
                files[fid]["size"] = len(data)
                files[fid]["sha256"] = digest
            self._update_index(mutate)

        self._run_exclusive(fid, session["client_id"], "WRITE_FILE", do)
        self._invalidate_caches(meta.get("name", file_name))
        log_event(user, "WRITE_FILE", fid, meta.get("level"), "granted", "success")
        return fid

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        fid, meta = self._authorize(user, file_name, OP_DELETE)

        def do():
            self.storage.delete_replicas(meta["owner"], fid)
            self._update_index(lambda files: files.pop(fid, None))

        self._run_exclusive(fid, session["client_id"], "DELETE_FILE", do)
        self._invalidate_caches(meta.get("name", file_name))
        log_event(user, "DELETE_FILE", fid, meta.get("level"), "granted", "success")
        return fid

    def authorize_read(self, session_id, file_name):
        """Permission check only (no content transfer)."""
        session = self._session(session_id)
        fid, _ = self._authorize(session["username"], file_name, OP_READ)
        return fid

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = str(keyword).lower()
        cache_dir = client_cache_dir(session["client_id"])
        files = self._load_index()
        results = []
        for fid in sorted(files):
            meta = files[fid]
            name = meta.get("name", "")
            if needle not in name.lower():
                continue
            if not is_allowed(meta.get("level"), meta.get("owner") == user, OP_READ):
                continue
            locations = [s for s in self.storage.server_names
                         if self.storage.has_replica(s, meta["owner"], fid)]
            results.append({
                "file_id": fid,
                "name": name,
                "owner": meta.get("owner"),
                "level": meta.get("level"),
                "locations": locations,
                "cached": os.path.isfile(os.path.join(cache_dir, name)),
            })
        log_event(user, "SEARCH_FILE", keyword, result=f"{len(results)} match(es)")
        return results

    def list_files(self, session_id, target_user=None):
        session = self._session(session_id)
        user = session["username"]
        target = target_user or user
        if target not in load_users():
            raise FSError("Unknown user.")
        files = self._load_index()
        listing = []
        for fid in sorted(files):
            meta = files[fid]
            if meta.get("owner") != target:
                continue
            if target != user and not is_allowed(meta.get("level"), False, OP_READ):
                continue
            replicas = {s: self.storage.has_replica(s, target, fid)
                        for s in self.storage.server_names}
            listing.append({
                "file_id": fid,
                "name": meta.get("name"),
                "owner": target,
                "level": meta.get("level"),
                "size": meta.get("size", 0),
                "created_at": meta.get("created_at"),
                "replicas": replicas,
            })
        log_event(user, "LIST_FILES", target, result=f"{len(listing)} file(s)")
        return listing

    def integrity_check(self, session_id):
        session = self._session(session_id)
        user = session["username"]
        files = self._load_index()
        report = []
        for fid in sorted(files):
            meta = files[fid]
            owner = meta.get("owner")
            expected = meta.get("sha256")
            statuses = self.storage.replica_status(owner, fid, expected)
            repaired = False
            if any(state != "ok" for state in statuses.values()):
                try:
                    self.storage.read_content(owner, fid, expected)
                    repaired = True
                except FSError:
                    pass
                statuses = self.storage.replica_status(owner, fid, expected)
            ok_count = sum(1 for state in statuses.values() if state == "ok")
            if ok_count == len(statuses):
                overall = "recovered" if repaired else "consistent"
            elif ok_count == 0:
                overall = "unrecoverable"
            else:
                overall = "degraded"
            report.append({
                "file_id": fid,
                "name": meta.get("name"),
                "owner": owner,
                "status": overall,
                "replicas": statuses,
            })
        log_event(user, "INTEGRITY_CHECK", "-", result=f"{len(report)} file(s) checked")
        return report

    # ------------------------------------------------------------ system
    def status(self):
        files = self._load_index()
        distribution = {s: 0 for s in self.storage.server_names}
        for fid, meta in files.items():
            for server in self.storage.server_names:
                if self.storage.has_replica(server, meta.get("owner"), fid):
                    distribution[server] += 1
        return {
            "active_sessions": self.sessions.count_active(),
            "max_clients": self.system_config["max_clients"],
            "servers": self.storage.health_report(),
            "file_count": len(files),
            "file_distribution": distribution,
        }

    def config_summary(self):
        return {
            "storage_server_count": len(self.system_config["storage_servers"]),
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def init_system(self):
        ensure_dirs()
        ensure_config_files()

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        if os.path.isdir(TEMP_DIR):
            for name in os.listdir(TEMP_DIR):
                if name.startswith("queue_") or name.endswith(".lock") or name.startswith(".tmp_"):
                    try:
                        os.remove(os.path.join(TEMP_DIR, name))
                    except OSError:
                        pass
        self.sessions.reset()
        self._update_index(lambda files: files.clear())
        ensure_dirs()
        log_event("system", "CLEANUP", "-", result="success")


def _clear_directory(path):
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
