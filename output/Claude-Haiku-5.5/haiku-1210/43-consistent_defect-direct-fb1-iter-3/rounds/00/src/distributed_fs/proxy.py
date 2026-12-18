"""Proxy server: coordinates authentication, access control, metadata,
concurrency control and storage servers."""

import os
import re
import time
import uuid
from contextlib import contextmanager

from distributed_fs import oplog, permissions, settings
from distributed_fs.auth import SessionManager
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, update_json
from distributed_fs.locking import FileLock, LockBusyError
from distributed_fs.storage import StorageCluster, sha256_text

BUSY_MESSAGE = "File is being written by another process, please retry later."
QUEUE_HISTORY = 200
_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


class Proxy:
    def __init__(self):
        settings.initialize_system()
        self.system_config = settings.load_system_config()
        self.server_names = list(self.system_config["storage_servers"])
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(self.server_names)
        self.sessions = SessionManager(self.max_clients)

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        session = self.sessions.get_session(session_id)
        if session is None:
            raise FSError("Session is no longer valid. Please login again.")
        return session

    def _load_index(self):
        return read_json(settings.INDEX_FILE, dict)

    def _update_json(self, path, lock_path, mutator):
        try:
            return update_json(path, lock_path, mutator, timeout=5.0, stale_after=self.operation_timeout)
        except LockBusyError:
            raise FSError(BUSY_MESSAGE)

    def _update_index(self, mutator):
        return self._update_json(settings.INDEX_FILE, settings.INDEX_LOCK, mutator)

    def _resolve(self, username, file_name):
        """Own file first; otherwise another user's file with the same name."""
        index = self._load_index()
        own_id = f"{username}_{file_name}"
        if own_id in index:
            return own_id, index[own_id]
        candidates = sorted(fid for fid, meta in index.items() if meta.get("name") == file_name)
        if not candidates:
            raise FSError("File not found.")
        return candidates[0], index[candidates[0]]

    @staticmethod
    def _check_name(file_name):
        if not file_name or not _NAME_RE.fullmatch(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")

    @contextmanager
    def _file_lock(self, file_id, shared=False, timeout=0.0):
        lock = FileLock(
            os.path.join(settings.TEMP_DIR, f"{file_id}.lock"),
            shared=shared,
            timeout=timeout,
            stale_after=self.operation_timeout,
        )
        try:
            lock.acquire()
        except LockBusyError:
            raise FSError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _queue_path(self, file_id):
        return os.path.join(settings.TEMP_DIR, f"queue_{file_id}.json")

    def _queue_lock_path(self, file_id):
        return os.path.join(settings.TEMP_DIR, f"queue_{file_id}.lock")

    def _queue_add(self, file_id, client_id, operation):
        entry = {
            "entry_id": uuid.uuid4().hex,
            "client_id": client_id,
            "timestamp": time.time(),
            "operation": operation,
            "status": "pending",
        }

        def mutate(data):
            entries = data.setdefault("entries", [])
            entries.append(entry)
            del entries[:-QUEUE_HISTORY]

        self._update_json(self._queue_path(file_id), self._queue_lock_path(file_id), mutate)
        return entry["entry_id"]

    def _queue_done(self, file_id, entry_id, status):
        def mutate(data):
            for entry in data.get("entries", []):
                if entry.get("entry_id") == entry_id:
                    entry["status"] = status

        self._update_json(self._queue_path(file_id), self._queue_lock_path(file_id), mutate)

    def _run_queued(self, file_id, client_id, operation, action):
        entry_id = self._queue_add(file_id, client_id, operation)
        try:
            result = action()
        except Exception:
            self._queue_done(file_id, entry_id, "failed")
            raise
        self._queue_done(file_id, entry_id, "completed")
        return result

    # ------------------------------------------------------- session / system

    def login(self, username, password, client_id):
        return self.sessions.open_session(username, password, client_id)

    def logout(self, session_id):
        session = self.sessions.close_session(session_id)
        if session:
            oplog.record(session["username"], "LOGOUT", "-", "SUCCESS", f"client={session['client_id']}")
        return session is not None

    def initialize(self):
        settings.initialize_system()
        oplog.record("system", "INIT", "-", "SUCCESS")

    def cleanup_system(self):
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
            settings.clear_directory(directory)
        self.sessions.reset()
        settings.initialize_system()
        oplog.record("system", "CLEANUP", "-", "SUCCESS")

    def config_summary(self):
        return {
            "storage_servers": len(self.server_names),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }

    # ---------------------------------------------------------- file operations

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        self._check_name(file_name)
        level = permissions.normalize_level(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly or private.")
        file_id = f"{user}_{file_name}"
        meta = {
            "owner": user,
            "name": file_name,
            "permission": level,
            "created": time.time(),
            "size": 0,
            "sha256": sha256_text(""),
            "replicas": list(self.server_names),
        }

        def mutate(index):
            if file_id in index:
                raise FSError("File already exists.")
            index[file_id] = meta

        with self._file_lock(file_id):
            def action():
                self._update_index(mutate)
                try:
                    self.storage.write_replicas(user, file_id, "")
                except Exception:
                    self._update_index(lambda index: index.pop(file_id, None))
                    raise

            self._run_queued(file_id, session["client_id"], "CREATE_FILE", action)
        oplog.record(user, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")

    def authorize_read(self, session_id, file_name):
        """Verify read access to a file; return (file_id, current sha256)."""
        session = self._session(session_id)
        user = session["username"]
        file_id, meta = self._resolve(user, file_name)
        permissions.verify(user, "read", file_id, meta["owner"], meta["permission"])
        return file_id, meta.get("sha256")

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id, meta = self._resolve(user, file_name)
        permissions.verify(user, "read", file_id, meta["owner"], meta["permission"])
        with self._file_lock(file_id, shared=True, timeout=2.0):
            content = self.storage.read_with_recovery(meta["owner"], file_id, meta.get("sha256"))
        oplog.record(user, "READ_FILE", file_id, "SUCCESS", f"size={len(content.encode('utf-8'))}")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        file_id, meta = self._resolve(user, file_name)
        owner = meta["owner"]
        permissions.verify(user, "write", file_id, owner, meta["permission"])
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError(f"File exceeds the maximum size of {self.max_file_size // 1024} KB.")
        digest = sha256_text(content)

        def mutate(index):
            if file_id not in index:
                raise FSError("File not found.")
            index[file_id].update(size=size, sha256=digest, modified=time.time())

        with self._file_lock(file_id):  # exclusive, non-blocking
            def action():
                self.storage.write_replicas(owner, file_id, content)
                self._update_index(mutate)

            self._run_queued(file_id, session["client_id"], "WRITE_FILE", action)
        oplog.record(user, "WRITE_FILE", file_id, "SUCCESS", f"size={size}")

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        file_id, meta = self._resolve(user, file_name)
        owner = meta["owner"]
        permissions.verify(user, "delete", file_id, owner, meta["permission"])

        def mutate(index):
            index.pop(file_id, None)

        with self._file_lock(file_id):
            def action():
                self.storage.delete_replicas(owner, file_id)
                self._update_index(mutate)

            self._run_queued(file_id, session["client_id"], "DELETE_FILE", action)
        oplog.record(user, "DELETE_FILE", file_id, "SUCCESS")

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        keyword = (keyword or "").strip().lower()
        if not keyword:
            raise FSError("Search keyword is required.")
        index = self._load_index()
        results = []
        for file_id in sorted(index):
            meta = index[file_id]
            if keyword not in str(meta.get("name", "")).lower():
                continue
            if not permissions.is_allowed("read", user, meta["owner"], meta["permission"]):
                continue
            results.append({
                "file_id": file_id,
                "owner": meta["owner"],
                "name": meta["name"],
                "permission": meta["permission"],
                "servers": self.storage.locations(meta["owner"], file_id),
            })
        oplog.record(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        index = self._load_index()
        files = []
        for file_id in sorted(index):
            meta = index[file_id]
            if meta["owner"] != target:
                continue
            if not permissions.is_allowed("read", user, meta["owner"], meta["permission"]):
                continue
            locations = self.storage.locations(target, file_id)
            files.append({
                "file_id": file_id,
                "name": meta["name"],
                "owner": target,
                "permission": meta["permission"],
                "size": meta.get("size", 0),
                "servers": locations,
                "missing": [s for s in self.server_names if s not in locations],
            })
        oplog.record(user, "LIST_FILES", target, "SUCCESS", f"count={len(files)}")
        return files

    def integrity_check(self):
        index = self._load_index()
        reports = []
        for file_id in sorted(index):
            meta = index[file_id]
            try:
                with self._file_lock(file_id, timeout=2.0):
                    result = self.storage.check_file(meta["owner"], file_id, meta.get("sha256"))
            except FSError:
                result = {"status": "busy", "states": {}, "repaired": []}
            result["file_id"] = file_id
            reports.append(result)
        oplog.record("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(reports)}")
        return reports

    def status(self):
        index = self._load_index()
        files = {}
        for file_id in sorted(index):
            meta = index[file_id]
            files[file_id] = {
                "owner": meta["owner"],
                "servers": self.storage.locations(meta["owner"], file_id),
            }
        return {
            "active_sessions": self.sessions.active_count(),
            "max_clients": self.max_clients,
            "servers": self.storage.health(),
            "files": files,
        }
