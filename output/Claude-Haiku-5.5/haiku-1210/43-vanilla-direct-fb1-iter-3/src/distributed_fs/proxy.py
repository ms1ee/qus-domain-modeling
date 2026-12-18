"""Proxy server: sessions, permission checks, concurrency control and storage access."""

import os
import shutil
import time

from distributed_fs import storage
from distributed_fs.config import ensure_config, load_system, load_users
from distributed_fs.errors import FSError
from distributed_fs.locking import BUSY_MESSAGE, FileLock, complete_operation, enqueue_operation
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_dirs
from distributed_fs.permissions import (
    LEVELS,
    check_access,
    get_level,
    is_valid_level,
    remove_level,
    set_level,
)
from distributed_fs.session import SessionManager

INVALID_NAME_CHARS = '/\\:*?"<>|'


class Proxy:
    def __init__(self):
        ensure_dirs()
        ensure_config()
        self.system_config = load_system()
        self.sessions = SessionManager(
            self.system_config["max_clients"],
            self.system_config["operation_timeout"],
        )

    # ----- helpers -----------------------------------------------------

    def _user(self, session_id):
        entry = self.sessions.get(session_id)
        if entry is None:
            raise FSError("Please login first.")
        return entry["username"]

    @staticmethod
    def _validate_name(name):
        if (
            not name
            or name in (".", "..")
            or name.startswith(".")
            or any(ch in name for ch in INVALID_NAME_CHARS)
        ):
            raise FSError("Invalid file name.")

    @staticmethod
    def _resolve(meta, user, name):
        """Prefer the current user's file, otherwise any user's file of that name."""
        key = f"{user}_{name}"
        if key in meta:
            return key
        matches = sorted(k for k, v in meta.items() if v.get("name") == name)
        return matches[0] if matches else None

    def _lookup(self, session_id, name):
        user = self._user(session_id)
        meta = storage.load_metadata()
        key = self._resolve(meta, user, name)
        if key is None:
            raise FSError("File not found.")
        return user, key, meta[key]

    def _check(self, user, operation, key, owner):
        level = get_level(key) or "private"
        if not check_access(user, operation, key, owner, level):
            raise FSError("Permission denied.")

    def _file_lock(self, key):
        return FileLock(
            f"file_{key}",
            timeout=0.0,
            stale_after=self.system_config["operation_timeout"],
        )

    def _run_locked(self, key, session_id, operation, action):
        lock = self._file_lock(key)
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        try:
            ticket = enqueue_operation(key, session_id, operation)
            try:
                result = action()
            except FSError:
                complete_operation(key, ticket, "failed")
                raise
            complete_operation(key, ticket, "done")
            return result
        finally:
            lock.release()

    @staticmethod
    def _sync_replicas(key, statuses, entry):
        names = [name for name, status in statuses.items() if status in ("ok", "recovered")]
        if names == entry.get("replicas"):
            return

        def mutate(meta):
            if key in meta:
                meta[key]["replicas"] = names

        storage.update_metadata(mutate)

    def _heal(self, key, entry):
        """Recover damaged replicas opportunistically; skipped if a writer is active."""
        lock = self._file_lock(key)
        if not lock.acquire():
            return
        try:
            report = storage.repair_replicas(key, entry)
            if report["valid"]:
                self._sync_replicas(key, report["statuses"], entry)
            if report["recovered"]:
                log_operation(
                    entry["owner"],
                    "RECOVER_REPLICA",
                    key,
                    "SUCCESS",
                    "servers=" + ",".join(report["recovered"]),
                )
        finally:
            lock.release()

    # ----- sessions ----------------------------------------------------

    def login(self, session_id, username, password):
        users = load_users()
        info = users.get(username)
        if not isinstance(info, dict) or info.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Login failed: invalid username or password.")
        self.sessions.login(session_id, username)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return username

    def logout(self, session_id):
        username = self.sessions.logout(session_id)
        if username:
            log_operation(username, "LOGOUT", "-", "SUCCESS", f"session={session_id}")
        return username

    # ----- file operations ---------------------------------------------

    def create_file(self, session_id, file_name, permission):
        user = self._user(session_id)
        self._validate_name(file_name)
        if not is_valid_level(permission):
            raise FSError("Invalid permission. Use one of: " + ", ".join(LEVELS) + ".")
        key = f"{user}_{file_name}"

        def action():
            if key in storage.load_metadata():
                raise FSError("File already exists.")
            written = storage.write_replicas(key, user, b"")
            entry = {
                "key": key,
                "name": file_name,
                "owner": user,
                "created": time.time(),
                "modified": time.time(),
                "size": 0,
                "checksum": storage.checksum(b""),
                "replicas": written,
            }

            def mutate(meta):
                meta[key] = entry

            storage.update_metadata(mutate)
            set_level(key, permission)

        self._run_locked(key, session_id, "CREATE", action)
        log_operation(user, "CREATE_FILE", key, "SUCCESS", f"permission={permission}")

    def read_file(self, session_id, file_name):
        user, key, entry = self._lookup(session_id, file_name)
        self._check(user, "read", key, entry["owner"])
        ticket = enqueue_operation(key, session_id, "READ")
        try:
            data = storage.read_valid_copy(key, entry)
        except FSError:
            complete_operation(key, ticket, "failed")
            raise
        complete_operation(key, ticket, "done")
        self._heal(key, entry)
        log_operation(user, "READ_FILE", key, "SUCCESS", f"size={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        user, key, entry = self._lookup(session_id, file_name)
        self._check(user, "write", key, entry["owner"])
        data = content.encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise FSError("File exceeds the maximum size limit (500KB).")

        def action():
            written = storage.write_replicas(key, entry["owner"], data)

            def mutate(meta):
                if key in meta:
                    meta[key].update(
                        size=len(data),
                        checksum=storage.checksum(data),
                        modified=time.time(),
                        replicas=written,
                    )

            storage.update_metadata(mutate)

        self._run_locked(key, session_id, "WRITE", action)
        log_operation(user, "WRITE_FILE", key, "SUCCESS", f"size={len(data)}")

    def delete_file(self, session_id, file_name):
        user, key, entry = self._lookup(session_id, file_name)
        self._check(user, "delete", key, entry["owner"])

        def action():
            storage.delete_replicas(key, entry["owner"])

            def mutate(meta):
                meta.pop(key, None)

            storage.update_metadata(mutate)
            remove_level(key)

        self._run_locked(key, session_id, "DELETE", action)
        log_operation(user, "DELETE_FILE", key, "SUCCESS")

    def search(self, session_id, keyword):
        user = self._user(session_id)
        meta = storage.load_metadata()
        results = []
        needle = keyword.lower()
        for key in sorted(meta):
            entry = meta[key]
            if needle in entry.get("name", "").lower():
                results.append({
                    "key": key,
                    "name": entry["name"],
                    "owner": entry["owner"],
                    "locations": storage.replica_locations(key, entry["owner"]),
                })
        log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, target_user=None):
        user = self._user(session_id)
        target = target_user or user
        meta = storage.load_metadata()
        files = []
        for key in sorted(meta):
            entry = meta[key]
            if entry.get("owner") != target:
                continue
            statuses, _ = storage.inspect_replicas(key, entry)
            files.append({
                "name": entry["name"],
                "key": key,
                "owner": target,
                "permission": get_level(key) or "private",
                "size": entry.get("size", 0),
                "distribution": statuses,
            })
        log_operation(user, "LIST_FILES", target, "SUCCESS", f"files={len(files)}")
        return files

    def integrity(self, session_id):
        user = self._user(session_id)
        meta = storage.load_metadata()
        report = []
        for key in sorted(meta):
            entry = meta[key]
            lock = self._file_lock(key)
            if not lock.acquire():
                report.append({"key": key, "name": entry["name"], "owner": entry["owner"],
                               "status": "BUSY", "replicas": {}})
                continue
            try:
                result = storage.repair_replicas(key, entry)
                statuses = result["statuses"]
                if not result["valid"]:
                    status = "LOST"
                elif result["recovered"]:
                    status = "RECOVERED"
                elif all(s == "ok" for s in statuses.values()):
                    status = "CONSISTENT"
                else:
                    status = "DEGRADED"
                if result["valid"]:
                    self._sync_replicas(key, statuses, entry)
            finally:
                lock.release()
            report.append({
                "key": key,
                "name": entry["name"],
                "owner": entry["owner"],
                "status": status,
                "replicas": statuses,
            })
        log_operation(user, "INTEGRITY_CHECK", "*", "SUCCESS", f"files={len(report)}")
        return report

    # ----- system ------------------------------------------------------

    def status(self, session_id=None):
        sessions = self.sessions.active()
        servers = {
            name: ("online" if storage.is_available(name) else "offline")
            for name in storage.storage_servers()
        }
        meta = storage.load_metadata()
        files = []
        for key in sorted(meta):
            entry = meta[key]
            files.append({
                "key": key,
                "owner": entry["owner"],
                "locations": storage.replica_locations(key, entry["owner"]),
            })
        return {
            "active_sessions": [
                {"session_id": sid, "username": entry.get("username", "?")}
                for sid, entry in sorted(sessions.items())
            ],
            "active_count": len(sessions),
            "max_clients": self.system_config["max_clients"],
            "servers": servers,
            "files": files,
        }

    def config(self):
        return dict(self.system_config)

    def init(self):
        ensure_dirs()
        ensure_config()
        return "System initialized."

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/ (config/ is kept)."""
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
        ensure_dirs()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
