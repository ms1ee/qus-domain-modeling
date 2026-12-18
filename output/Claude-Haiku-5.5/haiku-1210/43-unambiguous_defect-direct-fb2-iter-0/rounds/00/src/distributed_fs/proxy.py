"""Proxy server: validates sessions, permissions, locks, replication and logging."""

import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs import permissions
from distributed_fs.catalog import Catalog
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.op_queue import OperationQueue
from distributed_fs.paths import (CLIENTS_DIR, LOCKS_DIR, LOGS_DIR, PERMISSION_LEVELS,
                                  SERVERS_DIR, SERVER_NAMES, ensure_base_dirs)
from distributed_fs.sessions import SessionManager
from distributed_fs.settings import (ensure_default_config, load_system_config, load_users)
from distributed_fs.storage import StorageCluster, text_sha256


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        ensure_default_config()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))
        self.sessions = SessionManager(int(self.system_config.get("max_clients", 3)),
                                       self.timeout, self.timeout)
        self.catalog = Catalog(self.timeout, self.timeout)
        self.storage = StorageCluster(self.system_config)
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Please login first.")
        return session["username"], session["client_id"]

    def _optional_session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            return None, None
        return session["username"], session["client_id"]

    @staticmethod
    def _validate_name(file_name):
        name = (file_name or "").strip()
        if not name or name in (".", "..") or len(name) > 128:
            raise FSError("Invalid file name.")
        for ch in ("/", "\\", ":", "\0"):
            if ch in name:
                raise FSError("Invalid file name.")
        return name

    def _file_lock(self, ident):
        return FileLock(os.path.join(LOCKS_DIR, f"{ident}.lock"), wait=1.0,
                        stale_after=self.timeout,
                        busy_message="File is being written by another process, please retry later.")

    @contextmanager
    def _operation(self, client_id, user, op_type, target):
        """Record a queue entry and an operation log entry around one request."""
        info = {"target": target, "detail": ""}
        ticket = self.queue.enqueue(client_id, user, op_type, target)
        try:
            yield info
        except Exception as exc:
            message = str(exc) or exc.__class__.__name__
            self.queue.complete(ticket, "failed", message)
            log_operation(user, client_id, op_type, info["target"], "FAILED", message)
            raise
        self.queue.complete(ticket, "completed", info["detail"])
        log_operation(user, client_id, op_type, info["target"], "SUCCESS", info["detail"])

    def _authorize(self, user, client_id, file_name, operation, info):
        ident, meta = self.catalog.lookup(user, file_name)
        if ident is None:
            raise FSError("File not found.")
        info["target"] = ident
        granted = permissions.allowed(meta["permission"], operation, user, meta["owner"])
        log_operation(user, client_id, "PERMISSION_CHECK", ident,
                      "GRANTED" if granted else "DENIED",
                      f"operation={operation} permission={meta['permission']}")
        if not granted:
            raise FSError("Permission denied.")
        return ident, meta

    # ------------------------------------------------------------ session ops
    def login(self, username, password, client_id):
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username, client_id, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.open(client_id, username)
        except FSError as exc:
            log_operation(username, client_id, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, client_id, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Not logged in.")
        self.sessions.close(session_id)
        log_operation(session["username"], session["client_id"], "LOGOUT", "-", "SUCCESS", "")

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission="private"):
        user, client_id = self._session(session_id)
        name = self._validate_name(file_name)
        level = (permission or "").lower()
        if level not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        ident = f"{user}_{name}"
        with self._operation(client_id, user, "CREATE_FILE", ident) as info:
            info["detail"] = f"permission={level}"
            with self._file_lock(ident):
                if self.catalog.get(ident) is not None:
                    raise FSError("File already exists.")
                replicas = self.storage.placement()
                self.storage.write_replicas(user, ident, "", replicas)
                now = _now()
                self.catalog.add(ident, {
                    "name": name,
                    "owner": user,
                    "permission": level,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "sha256": text_sha256(""),
                    "replicas": replicas,
                })
        return ident

    def read_file(self, session_id, file_name):
        user, client_id = self._session(session_id)
        with self._operation(client_id, user, "READ_FILE", file_name) as info:
            ident, meta = self._authorize(user, client_id, file_name, "read", info)
            status, content, repaired = self.storage.synchronize(
                meta["owner"], ident, meta["replicas"], meta["sha256"])
            if repaired:
                log_operation(user, client_id, "RECOVERY", ident, "SUCCESS",
                              f"restored_replicas={','.join(repaired)}")
            if content is None:
                raise FSError("File content is unavailable on all storage servers.")
            info["detail"] = f"owner={meta['owner']} permission={meta['permission']} size={meta['size']}"
        return content

    def write_file(self, session_id, file_name, content):
        user, client_id = self._session(session_id)
        if not isinstance(content, str):
            raise FSError("File content must be text.")
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the maximum size of 500KB.")
        with self._operation(client_id, user, "WRITE_FILE", file_name) as info:
            ident, meta = self._authorize(user, client_id, file_name, "write", info)
            with self._file_lock(ident):
                if self.catalog.get(ident) is None:
                    raise FSError("File not found.")
                written = self.storage.write_replicas(meta["owner"], ident, content, meta["replicas"])
                self.catalog.modify(ident, {"size": size, "sha256": text_sha256(content),
                                            "modified": _now()})
            info["detail"] = f"size={size} replicas={','.join(written)}"
        return ident

    def delete_file(self, session_id, file_name):
        user, client_id = self._session(session_id)
        with self._operation(client_id, user, "DELETE_FILE", file_name) as info:
            ident, meta = self._authorize(user, client_id, file_name, "delete", info)
            with self._file_lock(ident):
                self.storage.delete_replicas(meta["owner"], ident, meta["replicas"])
                self.catalog.remove(ident)
            info["detail"] = f"owner={meta['owner']}"

    def search_files(self, session_id, keyword):
        user, client_id = self._session(session_id)
        needle = (keyword or "").lower()
        if not needle:
            raise FSError("A keyword is required.")
        files = self.catalog.files()
        locations = {}
        for server in self.storage.servers:
            if not self.storage.is_healthy(server):
                continue
            root = self.storage.root(server)
            for owner in os.listdir(root):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for entry in os.listdir(owner_dir):
                    if entry in files:
                        locations.setdefault(entry, []).append(server)
        matches = []
        for ident, meta in sorted(files.items()):
            if needle not in meta["name"].lower():
                continue
            if not permissions.allowed(meta["permission"], "read", user, meta["owner"]):
                continue
            matches.append({
                "identifier": ident,
                "name": meta["name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "locations": sorted(locations.get(ident, [])),
            })
        log_operation(user, client_id, "SEARCH", keyword, "SUCCESS", f"matches={len(matches)}")
        return matches

    def list_files(self, session_id, owner=None):
        user, client_id = self._session(session_id)
        target_owner = owner or user
        rows = []
        for ident, meta in sorted(self.catalog.files().items()):
            if meta["owner"] != target_owner:
                continue
            if not permissions.allowed(meta["permission"], "read", user, meta["owner"]):
                continue
            distribution = {s: self.storage.check_replica(meta["owner"], ident, s)
                            for s in meta["replicas"]}
            rows.append({
                "identifier": ident,
                "name": meta["name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "size": meta.get("size", 0),
                "replicas": distribution,
            })
        log_operation(user, client_id, "LIST_FILES", target_owner, "SUCCESS", f"files={len(rows)}")
        return rows

    # ---------------------------------------------------------- system ops
    def integrity_check(self, session_id=None):
        user, client_id = self._optional_session(session_id)
        results = []
        for ident, meta in sorted(self.catalog.files().items()):
            status, content, repaired = self.storage.synchronize(
                meta["owner"], ident, meta["replicas"], meta["sha256"])
            if content is None:
                result = "LOST"
            elif content and text_sha256(content) != meta["sha256"]:
                result = "CONTENT MISMATCH"
            elif repaired:
                result = "REPAIRED"
            elif all(v == "consistent" for v in status.values()):
                result = "OK"
            else:
                result = "DEGRADED"
            if repaired:
                log_operation(user, client_id, "RECOVERY", ident, "SUCCESS",
                              f"restored_replicas={','.join(repaired)}")
            log_operation(user, client_id, "INTEGRITY_CHECK", ident, result,
                          ", ".join(f"{s}={v}" for s, v in status.items()))
            results.append({"identifier": ident, "owner": meta["owner"],
                            "replicas": status, "result": result})
        return results

    def status(self):
        clients = []
        for sid, session in sorted(self.sessions.active().items()):
            clients.append({
                "session_id": sid,
                "client_id": session.get("client_id"),
                "username": session.get("username"),
                "login_time": session.get("login_time"),
            })
        return {
            "clients": clients,
            "max_clients": int(self.system_config.get("max_clients", 3)),
            "servers": self.storage.health_report(),
            "distribution": {s: self.storage.count_files(s) for s in self.storage.servers},
            "total_files": len(self.catalog.files()),
        }

    def config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_base_dirs()
        ensure_default_config()
        return "System initialized."

    def cleanup_system(self):
        """Delete user data in servers/, clients/ and logs/. Configuration is preserved."""
        for entry in os.listdir(SERVERS_DIR):
            target = os.path.join(SERVERS_DIR, entry)
            if os.path.isdir(target):
                shutil.rmtree(target, ignore_errors=True)
            else:
                try:
                    os.remove(target)
                except OSError:
                    pass
        for directory in (CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                target = os.path.join(directory, entry)
                if os.path.isdir(target):
                    shutil.rmtree(target, ignore_errors=True)
                else:
                    try:
                        os.remove(target)
                    except OSError:
                        pass
        ensure_base_dirs()
        for server in SERVER_NAMES:
            os.makedirs(os.path.join(SERVERS_DIR, server), exist_ok=True)
        return "System data cleaned up."
