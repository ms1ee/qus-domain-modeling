"""Proxy server: authentication, permission checks, concurrency control,
replication, recovery, queueing and logging for all file operations."""

import os
import re
import shutil
import time

from distributed_fs import paths
from distributed_fs.config import check_credentials, load_system_config
from distributed_fs.errors import FSError, LockBusyError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.logger import log_event
from distributed_fs.metadata import MetadataStore
from distributed_fs.permissions import is_allowed, normalize_permission
from distributed_fs.session import SessionManager
from distributed_fs.storage import ReplicaStore, sha256_hex

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
BUSY_MESSAGE = "File is being written by another process, please retry later."


def validate_name(file_name):
    if not file_name or not NAME_PATTERN.match(file_name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")


def _remove_contents(folder):
    if not os.path.isdir(folder):
        return
    for entry in os.listdir(folder):
        path = os.path.join(folder, entry)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            pass


class Proxy:
    def __init__(self):
        paths.ensure_base_dirs()
        self.system_config = load_system_config()
        self.max_file_size = int(self.system_config["max_file_size"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.metadata = MetadataStore()
        self.storage = ReplicaStore()
        self._users = {}  # session_id -> username (sessions owned by this process)
        self._queue_lock_path = os.path.join(paths.TEMP_DIR, "queue.lock")

    # ------------------------------------------------------------------ session
    def login(self, username, password):
        """Return (session_id, message). session_id is None on failure."""
        ok, message = check_credentials(username, password)
        if not ok:
            log_event(username, "LOGIN_FAILED", result="FAILED", details=message)
            return None, message
        session_id, error = self.sessions.register(username)
        if session_id is None:
            log_event(username, "LOGIN_FAILED", result="FAILED", details=error)
            return None, error
        self._users[session_id] = username
        log_event(username, "LOGIN_SUCCESS", result="OK", details="session=%s" % session_id)
        return session_id, "Login successful."

    def logout(self, session_id):
        username = self._users.pop(session_id, None)
        if username is None:
            return "Not logged in."
        try:
            self.sessions.unregister(session_id)
        except FSError:
            pass
        self._cleanup_temp()
        log_event(username, "LOGOUT", result="OK", details="session=%s" % session_id)
        return "Logged out."

    def _cleanup_temp(self):
        suffix = ".%d.tmp" % os.getpid()
        try:
            for name in os.listdir(paths.TEMP_DIR):
                if name.endswith(suffix):
                    os.remove(os.path.join(paths.TEMP_DIR, name))
        except OSError:
            pass

    def _user(self, session_id):
        user = self._users.get(session_id)
        if user is None:
            raise FSError("Please login first.")
        return user

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _identifier(owner, file_name):
        return "%s_%s" % (owner, file_name)

    def _resolve(self, user, file_name):
        """Return (identifier, entry, level) for the user's own file, else another user's file."""
        validate_name(file_name)
        index, perms = self.metadata.snapshot()
        identifier = self._identifier(user, file_name)
        if identifier not in index:
            others = sorted(key for key, entry in index.items() if entry.get("file_name") == file_name)
            if not others:
                raise FSError("File not found: %s" % file_name)
            identifier = others[0]
        entry = index[identifier]
        level = perms.get(identifier, "private")
        return identifier, entry, level

    def _check_access(self, user, owner, identifier, level, operation):
        allowed = is_allowed(user, owner, level, operation)
        log_event(
            user,
            "PERMISSION_CHECK",
            target=identifier,
            result="GRANTED" if allowed else "DENIED",
            details="operation=%s permission=%s" % (operation, level),
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _queue_path(self, identifier):
        return os.path.join(paths.TEMP_DIR, "queue_%s.json" % identifier)

    def _queue_add(self, session_id, operation, identifier):
        entry = {
            "client_id": session_id,
            "timestamp": time.time(),
            "operation": operation,
            "status": "pending",
        }
        with FileLock(self._queue_lock_path, exclusive=True, wait=5.0):
            path = self._queue_path(identifier)
            entries = read_json(path, [])
            entries.append(entry)
            write_json(path, entries)
            return len(entries) - 1

    def _queue_finish(self, identifier, position, status):
        try:
            with FileLock(self._queue_lock_path, exclusive=True, wait=5.0):
                path = self._queue_path(identifier)
                entries = read_json(path, [])
                if 0 <= position < len(entries):
                    entries[position]["status"] = status
                    entries[position]["finished"] = time.time()
                write_json(path, entries)
        except FSError:
            pass

    def _guarded(self, session_id, operation, identifier, exclusive, action):
        """Run ``action`` under the file lock, recording the operation in the queue."""
        position = self._queue_add(session_id, operation, identifier)
        status = "failed"
        try:
            lock = FileLock(
                os.path.join(paths.TEMP_DIR, "%s.lock" % identifier),
                exclusive=exclusive,
                wait=0.5,
                stale_after=self.operation_timeout,
            )
            if not lock.acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                result = action()
                status = "done"
                return result
            finally:
                lock.release()
        finally:
            self._queue_finish(identifier, position, status)

    def _fresh_entry(self, identifier):
        index, _ = self.metadata.snapshot()
        entry = index.get(identifier)
        if entry is None:
            raise FSError("File not found.")
        return entry

    def _write_replicas(self, owner, identifier, data):
        written = self.storage.write_all(owner, identifier, data)
        if not written:
            raise FSError("No storage server is available.")
        checksum = sha256_hex(data)
        now = time.time()

        def apply(index, perms):
            entry = index.get(identifier)
            if entry is None:
                raise FSError("File not found.")
            entry.update(size=len(data), checksum=checksum, modified=now)

        self.metadata.update(apply)
        return written

    def _read_replicas(self, user, owner, identifier, checksum):
        states, good = self.storage.collect(owner, identifier, checksum)
        if good is None:
            raise FSError("No valid replica is available for this file.")
        repaired = self.storage.repair(owner, identifier, checksum, states, good)
        if repaired:
            log_event(
                "system",
                "RECOVER_REPLICA",
                target=identifier,
                result="RECOVERED",
                details="servers=%s" % ",".join(repaired),
            )
        return good.decode("utf-8", errors="replace")

    # ------------------------------------------------------------ file ops
    def create_file(self, session_id, file_name, permission):
        user = self._user(session_id)
        validate_name(file_name)
        level = normalize_permission(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, private or shared.")
        identifier = self._identifier(user, file_name)

        def action():
            index, _ = self.metadata.snapshot()
            if identifier in index:
                raise FSError("File already exists.")
            data = b""
            written = self.storage.write_all(user, identifier, data)
            if not written:
                raise FSError("No storage server is available.")
            now = time.time()

            def apply(idx, perms):
                if identifier in idx:
                    raise FSError("File already exists.")
                idx[identifier] = {
                    "owner": user,
                    "file_name": file_name,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": sha256_hex(data),
                    "replicas": written,
                }
                perms[identifier] = level

            self.metadata.update(apply)
            return written

        self._guarded(session_id, "CREATE_FILE", identifier, True, action)
        log_event(user, "CREATE_FILE", target=identifier, result="OK", details="permission=%s" % level)
        return "File created successfully."

    def read_file(self, session_id, file_name):
        user = self._user(session_id)
        identifier, entry, level = self._resolve(user, file_name)
        self._check_access(user, entry["owner"], identifier, level, "read")

        def action():
            fresh = self._fresh_entry(identifier)
            return self._read_replicas(user, fresh["owner"], identifier, fresh["checksum"])

        content = self._guarded(session_id, "READ_FILE", identifier, False, action)
        log_event(user, "READ_FILE", target=identifier, result="OK", details="size=%d" % len(content))
        return content

    def write_file(self, session_id, file_name, content):
        user = self._user(session_id)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File content exceeds the maximum size of %d bytes." % self.max_file_size)
        identifier, entry, level = self._resolve(user, file_name)
        self._check_access(user, entry["owner"], identifier, level, "write")

        def action():
            fresh = self._fresh_entry(identifier)
            return self._write_replicas(fresh["owner"], identifier, data)

        self._guarded(session_id, "WRITE_FILE", identifier, True, action)
        log_event(user, "WRITE_FILE", target=identifier, result="OK", details="size=%d" % len(data))
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        user = self._user(session_id)
        identifier, entry, level = self._resolve(user, file_name)
        self._check_access(user, entry["owner"], identifier, level, "delete")
        owner = entry["owner"]

        def action():
            for server in self.storage.servers:
                self.storage.remove(server, owner, identifier)

            def apply(index, perms):
                index.pop(identifier, None)
                perms.pop(identifier, None)

            self.metadata.update(apply)

        self._guarded(session_id, "DELETE_FILE", identifier, True, action)
        log_event(user, "DELETE_FILE", target=identifier, result="OK")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        user = self._user(session_id)
        needle = keyword.lower()
        index, perms = self.metadata.snapshot()
        results = []
        for identifier in sorted(index):
            entry = index[identifier]
            name = entry.get("file_name", "")
            if needle not in name.lower():
                continue
            owner = entry["owner"]
            level = perms.get(identifier, "private")
            if not is_allowed(user, owner, level, "read"):
                continue
            locations = [s for s in self.storage.servers if self.storage.exists(s, owner, identifier)]
            results.append({
                "identifier": identifier,
                "owner": owner,
                "file_name": name,
                "permission": level,
                "locations": locations,
            })
        log_event(user, "SEARCH_FILES", target=keyword, result="OK", details="matches=%d" % len(results))
        return results

    def list_files(self, session_id, owner=None):
        user = self._user(session_id)
        target = owner or user
        index, perms = self.metadata.snapshot()
        results = []
        for identifier in sorted(index):
            entry = index[identifier]
            if entry["owner"] != target:
                continue
            level = perms.get(identifier, "private")
            if not is_allowed(user, entry["owner"], level, "read"):
                continue
            distribution = {}
            for server in self.storage.servers:
                state, _ = self.storage.state(server, entry["owner"], identifier, entry["checksum"])
                distribution[server] = state
            results.append({
                "identifier": identifier,
                "owner": entry["owner"],
                "file_name": entry["file_name"],
                "permission": level,
                "size": entry.get("size", 0),
                "replicas": distribution,
            })
        log_event(user, "LIST_FILES", target=target, result="OK", details="count=%d" % len(results))
        return results

    def integrity_check(self, session_id):
        user = self._user(session_id)
        index, _ = self.metadata.snapshot()
        report = []
        for identifier in sorted(index):
            entry = index[identifier]
            owner = entry["owner"]
            checksum = entry["checksum"]
            before, good = self.storage.collect(owner, identifier, checksum)
            repaired = self.storage.repair(owner, identifier, checksum, before, good) if good is not None else []
            after = dict(before)
            for server in repaired:
                after[server] = "OK"
            if good is None:
                status = "LOST"
            elif all(state == "OK" for state in after.values()):
                status = "RECOVERED" if repaired else "CONSISTENT"
            else:
                status = "DEGRADED"
            log_event(user, "INTEGRITY_CHECK", target=identifier, result=status)
            report.append({
                "identifier": identifier,
                "owner": owner,
                "file_name": entry["file_name"],
                "replicas": before,
                "repaired": repaired,
                "status": status,
            })
        return report

    # ------------------------------------------------------------ system
    def system_status(self):
        live = self.sessions.active_sessions()
        index, _ = self.metadata.snapshot()
        servers = self.storage.health()
        distribution = {}
        for server in self.storage.servers:
            distribution[server] = sum(
                1 for identifier, entry in index.items()
                if self.storage.exists(server, entry["owner"], identifier)
            )
        return {
            "active_sessions": len(live),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "distribution": distribution,
            "total_files": len(index),
        }

    def config_summary(self):
        return {
            "storage_servers": len(self.storage.servers),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.operation_timeout),
        }

    def init_system(self):
        paths.ensure_base_dirs()
        self.system_config = load_system_config()
        log_event("system", "INIT_SYSTEM", result="OK")
        return "System initialized."

    def cleanup_system(self):
        for folder in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _remove_contents(folder)
        paths.ensure_base_dirs()
        write_json(paths.PERMISSIONS_FILE, {})
        log_event("system", "CLEANUP_SYSTEM", result="OK")
        return "System cleaned up."
