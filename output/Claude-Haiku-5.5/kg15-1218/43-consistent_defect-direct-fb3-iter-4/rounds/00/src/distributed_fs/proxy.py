"""Proxy server: the only component that touches storage, metadata and sessions.

Shared state lives in JSON files so several client processes can cooperate.
"""

import os
import shutil

from . import paths
from .config import ensure_config_files, load_system_config, load_users, write_json
from .errors import FSError
from .locking import FileLock
from .logger import log_operation, log_permission_check
from .operation_queue import OperationQueue
from .permissions import is_allowed, normalize_permission
from .registry import FileRegistry
from .sessions import SessionStore
from .storage import StorageCluster
from .validation import validate_file_name

BUSY_WRITE_MESSAGE = "File is being written by another process. Please retry later."


class Proxy:
    def __init__(self):
        paths.ensure_base_dirs()
        ensure_config_files()
        cfg = load_system_config()
        cfg["cache_size"] = int(cfg["cache_size"])
        cfg["max_clients"] = int(cfg["max_clients"])
        cfg["operation_timeout"] = int(cfg["operation_timeout"])
        cfg["max_file_size"] = int(cfg["max_file_size"])
        self.system_config = cfg
        self.timeout = cfg["operation_timeout"]
        self.max_clients = cfg["max_clients"]
        self.max_file_size = cfg["max_file_size"]
        self.server_names = list(cfg["storage_servers"])
        for name in self.server_names:
            os.makedirs(os.path.join(paths.SERVERS_DIR, name), exist_ok=True)
        self.storage = StorageCluster(self.server_names)
        self.sessions = SessionStore(self.max_clients, self.timeout)
        self.registry = FileRegistry(self.timeout)
        self.queue = OperationQueue(self.timeout)

    # ----- helpers -------------------------------------------------------

    def _file_lock(self, file_id, wait=0.0):
        return FileLock(
            f"file_{file_id}",
            timeout=self.timeout,
            wait=wait,
            busy_message=BUSY_WRITE_MESSAGE,
        )

    def _authorize(self, username, operation, file_id, meta):
        level = meta["permission"]
        granted = is_allowed(operation, username, meta["owner"], level)
        log_permission_check(username, operation, file_id, level,
                             "GRANTED" if granted else "DENIED")
        if not granted:
            raise FSError("Permission denied.")

    def _lookup(self, username, file_name):
        validate_file_name(file_name)
        file_id = self.registry.resolve(username, file_name)
        if file_id is None:
            raise FSError("File not found.")
        meta = self.registry.get(file_id)
        if meta is None:
            raise FSError("File not found.")
        return file_id, meta

    def _read_content(self, owner, file_id):
        """Read the file; repair replicas when no other process is writing."""
        lock = self._file_lock(file_id, wait=0.0)
        if lock.acquire():
            try:
                obs = self.storage.observe(owner, file_id)
                content = self.storage.majority_content(obs)
                repaired = self.storage.repair(owner, file_id, content, obs)
                if repaired:
                    log_operation("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                                  {"servers": ",".join(repaired)})
                return content
            finally:
                lock.release()
        obs = self.storage.observe(owner, file_id)
        return self.storage.majority_content(obs)

    @staticmethod
    def _verdict(obs, meta):
        ok_contents = {s: info["content"] for s, info in obs.items() if info["state"] == "ok"}
        if not ok_contents:
            return "LOST - no replica available", None
        distinct = set(ok_contents.values())
        if len(distinct) > 1:
            counts = list(ok_contents.values())
            majority = max(set(counts), key=counts.count)
            return "INCONSISTENT - replica contents differ", majority
        content = next(iter(distinct))
        if len(content.encode("utf-8")) != meta.get("size"):
            return "CORRUPT - size mismatch", content
        if any(info["state"] != "ok" for info in obs.values()):
            return "DEGRADED - missing or offline replica", content
        return "CONSISTENT", content

    # ----- session -------------------------------------------------------

    def login(self, username, password, client_id=None):
        users = load_users()
        info = users.get(username) if isinstance(username, str) else None
        if not isinstance(info, dict) or info.get("password") != password:
            log_operation(username or "anonymous", "LOGIN_FAILED", "-", "FAILURE")
            raise FSError("Login failed: invalid username or password.")
        cid = client_id or f"client_{os.getpid()}"
        session_id = self.sessions.create(username, cid)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", {"client": cid})
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ----- file operations -----------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self.sessions.get(session_id)
        user = session["username"]
        validate_file_name(file_name)
        level = normalize_permission(permission)
        file_id = f"{user}_{file_name}"
        if self.registry.get(file_id) is not None:
            raise FSError("File already exists.")

        record = self.queue.enqueue(file_id, session["client_id"], "CREATE")
        status = "failed"
        try:
            with self._file_lock(file_id):
                replicas = self.storage.write_replicas(user, file_id, "")
                self.registry.add(file_id, owner=user, name=file_name,
                                  permission=level, size=0, replicas=replicas)
            status = "completed"
        finally:
            self.queue.complete(file_id, record, status)
        log_operation(user, "CREATE_FILE", file_id, "SUCCESS", {"permission": level})

    def read_file(self, session_id, file_name):
        session = self.sessions.get(session_id)
        user = session["username"]
        file_id, meta = self._lookup(user, file_name)
        self._authorize(user, "read", file_id, meta)
        content = self._read_content(meta["owner"], file_id)
        log_operation(user, "READ_FILE", file_id, "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        session = self.sessions.get(session_id)
        user = session["username"]
        content = "" if content is None else str(content)
        file_id, meta = self._lookup(user, file_name)
        self._authorize(user, "write", file_id, meta)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError(f"File too large. Maximum size is {self.max_file_size // 1024}KB.")

        record = self.queue.enqueue(file_id, session["client_id"], "WRITE")
        status = "failed"
        try:
            with self._file_lock(file_id):
                replicas = self.storage.write_replicas(meta["owner"], file_id, content)
                self.registry.update(file_id, size=size, replicas=replicas)
            status = "completed"
        finally:
            self.queue.complete(file_id, record, status)
        log_operation(user, "WRITE_FILE", file_id, "SUCCESS", {"size": size})

    def delete_file(self, session_id, file_name):
        session = self.sessions.get(session_id)
        user = session["username"]
        file_id, meta = self._lookup(user, file_name)
        self._authorize(user, "delete", file_id, meta)

        record = self.queue.enqueue(file_id, session["client_id"], "DELETE")
        status = "failed"
        try:
            with self._file_lock(file_id):
                self.storage.delete_replicas(meta["owner"], file_id)
                self.registry.remove(file_id)
            status = "completed"
        finally:
            self.queue.complete(file_id, record, status)
        log_operation(user, "DELETE_FILE", file_id, "SUCCESS")

    def search_files(self, session_id, keyword):
        session = self.sessions.get(session_id)
        user = session["username"]
        keyword = (keyword or "").lower()
        results = {}
        for owner, file_id, server in self.storage.scan():
            if keyword not in file_id.lower():
                continue
            meta = self.registry.get(file_id)
            if meta is None or not is_allowed("read", user, meta["owner"], meta["permission"]):
                continue
            results.setdefault(file_id, set()).add(server)
        log_operation(user, "SEARCH_FILES", keyword, "SUCCESS", {"matches": len(results)})
        return [
            {"file_id": fid, "locations": sorted(servers)}
            for fid, servers in sorted(results.items())
        ]

    def list_files(self, session_id, owner=None):
        session = self.sessions.get(session_id)
        user = session["username"]
        target = owner or user
        if target not in load_users():
            raise FSError(f"Unknown user: {target}.")
        entries = []
        for file_id, meta in self.registry.list_all().items():
            if meta["owner"] != target:
                continue
            if not is_allowed("read", user, meta["owner"], meta["permission"]):
                continue
            entries.append({
                "file_id": file_id,
                "name": meta["name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "size": meta.get("size", 0),
                "replicas": self.storage.locate(meta["owner"], file_id),
            })
        return entries

    # ----- integrity, status, system -------------------------------------

    def integrity_check(self, session_id):
        session = self.sessions.get(session_id)
        user = session["username"]
        lines = []
        for file_id, meta in self.registry.list_all().items():
            owner = meta["owner"]
            lock = self._file_lock(file_id, wait=0.0)
            busy = not lock.acquire()
            try:
                obs = self.storage.observe(owner, file_id)
                verdict, content = self._verdict(obs, meta)
                repaired = []
                if not busy and content is not None:
                    repaired = self.storage.repair(owner, file_id, content, obs)
            finally:
                lock.release()
            states = " ".join(f"{s}={obs[s]['state']}" for s in obs)
            line = f"{file_id}: {states} | {verdict}"
            if repaired:
                line += f" | repaired: {', '.join(repaired)}"
            if busy:
                line += " | busy (repair skipped)"
            lines.append(line)
        log_operation(user, "INTEGRITY_CHECK", "all", "SUCCESS", {"files": len(lines)})
        return lines

    def system_status(self):
        distribution = {}
        for file_id, meta in self.registry.list_all().items():
            distribution[file_id] = self.storage.locate(meta["owner"], file_id)
        return {
            "active_sessions": self.sessions.count_active(),
            "max_clients": self.max_clients,
            "storage": self.storage.status(),
            "distribution": distribution,
        }

    def config_info(self):
        return {
            "storage_servers": len(self.server_names),
            "max_clients": self.max_clients,
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.timeout,
        }

    def init_system(self):
        paths.ensure_base_dirs()
        for name in self.server_names:
            os.makedirs(os.path.join(paths.SERVERS_DIR, name), exist_ok=True)
        ensure_config_files()

    def cleanup_system(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                target = os.path.join(directory, entry)
                try:
                    if os.path.isdir(target) and not os.path.islink(target):
                        shutil.rmtree(target, ignore_errors=True)
                    else:
                        os.remove(target)
                except OSError:
                    pass
        paths.ensure_base_dirs()
        for name in self.server_names:
            os.makedirs(os.path.join(paths.SERVERS_DIR, name), exist_ok=True)
        # File registries describe stored data, so they are reset with it.
        # User accounts and system configuration are preserved.
        self.registry.reset()
        write_json(paths.METADATA_FILE, {})
