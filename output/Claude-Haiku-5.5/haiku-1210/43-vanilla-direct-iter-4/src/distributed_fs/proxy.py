"""Proxy server: validates sessions, enforces permissions, coordinates storage."""

import os
import shutil
import time
import uuid

from .config import (CLIENTS_DIR, LOCKS_DIR, LOGS_DIR, MAX_FILE_BYTES, OP_TIMEOUT,
                     PERMISSION_LEVELS, SERVER_NAMES, SERVERS_DIR, TEMP_DIR, FSError,
                     ensure_layout, load_system_config, make_identifier, read_json,
                     validate_file_name, write_json)
from .filelock import FileLock
from .logger import log_operation
from .permissions import PermissionManager
from .session import SessionManager, authenticate
from .storage import StorageManager, sha256_text


def _set_status(entries, entry_id, status):
    for entry in entries:
        if entry.get("id") == entry_id:
            entry["status"] = status
            entry["updated"] = time.time()
            break


def _clear_dir(path):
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


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        cfg = self.system_config
        self.max_clients = int(cfg.get("max_clients", 3))
        self.max_file_bytes = int(cfg.get("max_file_size", MAX_FILE_BYTES))
        self.operation_timeout = int(cfg.get("operation_timeout", OP_TIMEOUT))
        self.storage = StorageManager(
            server_names=cfg.get("storage_servers", list(SERVER_NAMES)),
            replica_count=int(cfg.get("replica_count", 2)),
        )
        self.sessions = SessionManager(self.max_clients)
        self.permissions = PermissionManager()

    # ----- helpers ----------------------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise FSError("Not logged in. Please login first.")
        rec = self.sessions.get(session_id)
        if rec is None or rec.get("status") != "online":
            raise FSError("Session is invalid. Please login again.")
        return rec

    def _resolve(self, user, name):
        """Return (identifier, owner): the user's own file first, else another user's."""
        meta = self.storage.load_metadata()
        ident = make_identifier(user, name)
        if ident in meta:
            return ident, meta[ident].get("owner", user)
        for other_ident, entry in meta.items():
            if entry.get("name") == name:
                return other_ident, entry.get("owner")
        raise FSError("File not found.")

    def _queue_path(self, ident):
        return os.path.join(TEMP_DIR, f"queue_{ident}")

    def _queue_mutate(self, ident, func):
        with FileLock(os.path.join(LOCKS_DIR, f"queue_{ident}.lock")):
            path = self._queue_path(ident)
            entries = read_json(path, [])
            if not isinstance(entries, list):
                entries = []
            result = func(entries)
            write_json(path, entries)
            return result

    @staticmethod
    def _new_entry(client_id, operation, status):
        return {
            "id": uuid.uuid4().hex,
            "client_id": client_id,
            "timestamp": time.time(),
            "operation": operation,
            "status": status,
        }

    def _exclusive(self, ident, client_id, operation, func):
        """Run a write-type operation under the per-file lock with queue bookkeeping."""
        lock = FileLock(os.path.join(LOCKS_DIR, f"{ident}.lock"), stale_after=OP_TIMEOUT, wait=0)
        if not lock.try_acquire():
            rejected = self._new_entry(client_id, operation, "REJECTED")
            self._queue_mutate(ident, lambda e: e.append(rejected))
            raise FSError("File is being written by another process. Please retry later.")
        try:
            entry = self._new_entry(client_id, operation, "RUNNING")
            self._queue_mutate(ident, lambda e: e.append(entry))
            status = "FAILED"
            try:
                result = func()
                status = "COMPLETED"
                return result
            finally:
                self._queue_mutate(ident, lambda e: _set_status(e, entry["id"], status))
        finally:
            lock.release()

    # ----- sessions ---------------------------------------------------------
    def login(self, username, password, client_id):
        if not authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", None, "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.register(username, client_id)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", None, "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        rec = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(rec.get("username"), "LOGOUT", None, "SUCCESS")

    # ----- file operations --------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        sess = self._session(session_id)
        user = sess["username"]
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        ident = make_identifier(user, file_name)

        def action():
            if ident in self.storage.load_metadata():
                raise FSError("File already exists.")
            replicas = self.storage.write_replicas(user, ident, "")
            now = time.strftime("%Y-%m-%d %H:%M:%S")

            def add(meta):
                meta[ident] = {
                    "identifier": ident,
                    "owner": user,
                    "name": file_name,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "sha256": sha256_text(""),
                    "replicas": list(replicas),
                }
            self.storage.update_metadata(add)
            self.permissions.set_level(ident, permission)
            return replicas

        try:
            self._exclusive(ident, sess["client_id"], "CREATE_FILE", action)
        except FSError as exc:
            log_operation(user, "CREATE_FILE", ident, "FAILURE", str(exc))
            raise
        log_operation(user, "CREATE_FILE", ident, "SUCCESS", f"permission={permission}")

    def read_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]
        validate_file_name(file_name)
        ident, owner = self._resolve(user, file_name)
        try:
            self.permissions.require(user, owner, ident, "read")
            content = self.storage.read_content(owner, ident)
        except FSError as exc:
            log_operation(user, "READ_FILE", ident, "FAILURE", str(exc))
            raise
        log_operation(user, "READ_FILE", ident, "SUCCESS", f"size={len(content.encode('utf-8'))}")
        return content

    def write_file(self, session_id, file_name, content):
        sess = self._session(session_id)
        user = sess["username"]
        validate_file_name(file_name)
        size = len(content.encode("utf-8"))
        if size > self.max_file_bytes:
            raise FSError("File exceeds the 500KB size limit.")
        ident, owner = self._resolve(user, file_name)
        try:
            self.permissions.require(user, owner, ident, "write")

            def action():
                replicas = self.storage.write_replicas(owner, ident, content)
                sha = sha256_text(content)
                now = time.strftime("%Y-%m-%d %H:%M:%S")

                def upd(meta):
                    entry = meta.get(ident)
                    if entry is None:
                        raise FSError("File not found.")
                    entry.update({"size": size, "sha256": sha, "modified": now,
                                  "replicas": list(replicas)})
                self.storage.update_metadata(upd)
                return replicas

            self._exclusive(ident, sess["client_id"], "WRITE_FILE", action)
        except FSError as exc:
            log_operation(user, "WRITE_FILE", ident, "FAILURE", str(exc))
            raise
        log_operation(user, "WRITE_FILE", ident, "SUCCESS", f"size={size}")

    def delete_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]
        validate_file_name(file_name)
        ident, owner = self._resolve(user, file_name)
        try:
            self.permissions.require(user, owner, ident, "delete")

            def action():
                self.storage.delete_replicas(owner, ident)

                def rm(meta):
                    meta.pop(ident, None)
                self.storage.update_metadata(rm)
                self.permissions.remove(ident)

            self._exclusive(ident, sess["client_id"], "DELETE_FILE", action)
        except FSError as exc:
            log_operation(user, "DELETE_FILE", ident, "FAILURE", str(exc))
            raise
        log_operation(user, "DELETE_FILE", ident, "SUCCESS")

    def search_files(self, session_id, keyword):
        sess = self._session(session_id)
        needle = keyword.lower()
        results = []
        for ident, entry in sorted(self.storage.load_metadata().items()):
            if needle in str(entry.get("name", "")).lower():
                results.append({
                    "identifier": ident,
                    "name": entry.get("name"),
                    "owner": entry.get("owner"),
                    "replicas": list(entry.get("replicas", [])),
                    "permission": self.permissions.get_level(ident),
                })
        log_operation(sess["username"], "SEARCH", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, target_user=None):
        sess = self._session(session_id)
        owner = target_user or sess["username"]
        results = []
        for ident, entry in sorted(self.storage.load_metadata().items()):
            if entry.get("owner") != owner:
                continue
            results.append({
                "identifier": ident,
                "name": entry.get("name"),
                "owner": owner,
                "size": entry.get("size", 0),
                "replicas": list(entry.get("replicas", [])),
                "permission": self.permissions.get_level(ident),
            })
        log_operation(sess["username"], "LIST_FILES", owner, "SUCCESS", f"count={len(results)}")
        return results

    # ----- system -----------------------------------------------------------
    def integrity_check(self):
        reports = []
        for ident, entry in sorted(self.storage.load_metadata().items()):
            reports.append(self.storage.integrity(entry.get("owner"), ident))
        log_operation(None, "INTEGRITY_CHECK", None, "SUCCESS", f"files={len(reports)}")
        return reports

    def status(self):
        meta = self.storage.load_metadata()
        health = self.storage.health_report()
        servers = []
        for name in self.storage.server_names:
            count = sum(1 for e in meta.values() if name in e.get("replicas", []))
            servers.append({"name": name, "healthy": health[name], "files": count})
        distribution = [
            {"identifier": ident, "owner": e.get("owner"), "replicas": list(e.get("replicas", []))}
            for ident, e in sorted(meta.items())
        ]
        return {
            "active_sessions": self.sessions.active(),
            "max_clients": self.max_clients,
            "servers": servers,
            "distribution": distribution,
        }

    def config_summary(self):
        return {
            "storage_servers": len(self.storage.server_names),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config.get("cache_size", 5)),
            "operation_timeout": self.operation_timeout,
        }

    def init_system(self):
        ensure_layout()
        log_operation(None, "INIT_SYSTEM", None, "SUCCESS")

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_dir(directory)
        ensure_layout()
        log_operation(None, "CLEANUP_SYSTEM", None, "SUCCESS")
