"""Proxy server: authentication, sessions, permissions, replicas and operation queue."""
import hmac
import os
import shutil
import time

from distributed_fs import permissions, sessions, settings, storage
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, update_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.naming import validate_file_name
from distributed_fs.paths import (
    CLIENTS_DIR,
    INDEX_FILE,
    LOGS_DIR,
    SERVER_NAMES,
    SERVERS_DIR,
    TEMP_DIR,
)

BUSY_MESSAGE = "File is being written by another process, please retry later."
INDEX_LOCK = "index"
EMPTY_INDEX = {"files": {}}


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    """Coordinates all file operations. Each method except login/integrity/status
    takes the session_id returned by login()."""

    def __init__(self):
        settings.ensure_layout()
        self.system_config = settings.load_system_config()
        self.operation_timeout = self.system_config["operation_timeout"]
        self.max_file_size = self.system_config["max_file_size"]
        self.max_clients = self.system_config["max_clients"]

    # ------------------------------------------------------------------ helpers
    def _load_index(self):
        data = read_json(INDEX_FILE, EMPTY_INDEX)
        files = data.get("files", {}) if isinstance(data, dict) else {}
        return files if isinstance(files, dict) else {}

    @staticmethod
    def _resolve(index, username, file_name):
        """Own file first, otherwise another user's file with the same name."""
        own = "%s_%s" % (username, file_name)
        if own in index:
            return own
        matches = sorted(k for k, e in index.items() if e.get("file_name") == file_name)
        return matches[0] if matches else None

    @staticmethod
    def _require_session(session_id):
        session = sessions.get_session(session_id)
        if session is None:
            raise FSError("Not logged in or session expired. Please login first.")
        return session

    def _enqueue(self, session, operation, target):
        name = "queue_%d_%s_%s.json" % (time.time_ns(), session["client_id"], operation)
        path = os.path.join(TEMP_DIR, name)
        write_json(path, {
            "client_id": session["client_id"],
            "username": session["username"],
            "request_timestamp": _now(),
            "operation_type": operation,
            "target": target,
            "status": "pending",
        })
        return path

    @staticmethod
    def _finish_queue(path, status, message=""):
        entry = read_json(path, {})
        if not isinstance(entry, dict):
            entry = {}
        entry["status"] = status
        entry["message"] = message
        entry["completed_at"] = _now()
        write_json(path, entry)

    def _execute(self, session_id, operation, target, func):
        """Run an operation through the operation queue with logging."""
        session = self._require_session(session_id)
        ctx = {"target": target, "permission": "-"}
        queue_path = self._enqueue(session, operation, target)
        try:
            result = func(session, ctx)
        except FSError as exc:
            self._finish_queue(queue_path, "failed", str(exc))
            log_operation(session["username"], operation, ctx["target"],
                          ctx["permission"], "FAILED: %s" % exc)
            raise
        self._finish_queue(queue_path, "done")
        log_operation(session["username"], operation, ctx["target"],
                      ctx["permission"], "SUCCESS")
        return result

    def _store_replicas(self, owner, key, data):
        return [s for s in SERVER_NAMES if storage.write_replica(s, owner, key, data)]

    @staticmethod
    def _new_entry(owner, file_name, key, data, replicas):
        now = _now()
        return {
            "owner": owner,
            "file_name": file_name,
            "key": key,
            "size": len(data),
            "checksum": storage.checksum(data),
            "created_at": now,
            "updated_at": now,
            "replicas": replicas,
        }

    @staticmethod
    def _distribution(entry):
        states = storage.inspect(entry["owner"], entry["key"], entry["checksum"], SERVER_NAMES)
        return {s: st for s, (st, _) in states.items()}

    # ------------------------------------------------------------ authentication
    def login(self, client_id, username, password):
        """Authenticate a user and create a session. Returns the session id."""
        users = settings.load_users()
        record = users.get(username) if isinstance(username, str) else None
        stored = record.get("password", "") if isinstance(record, dict) else ""
        valid = record is not None and hmac.compare_digest(
            str(stored).encode("utf-8"), str(password).encode("utf-8"))
        if not valid:
            log_operation(username, "LOGIN_FAILED", "-", "-", "FAILED")
            raise FSError("Invalid username or password.")
        session_id = sessions.create_session(client_id, username, self.max_clients)
        log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = sessions.get_session(session_id)
        if session is None:
            raise FSError("Not logged in or session expired.")
        sessions.end_session(session_id)
        log_operation(session["username"], "LOGOUT", "-", "-", "SUCCESS")

    def get_username(self, session_id):
        return self._require_session(session_id)["username"]

    # -------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission="private"):
        validate_file_name(file_name)
        if permission not in permissions.LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")

        def func(session, ctx):
            user = session["username"]
            key = "%s_%s" % (user, file_name)
            ctx["target"] = key
            ctx["permission"] = permission
            lock = FileLock(key, self.operation_timeout)
            if not lock.acquire(0):
                raise FSError(BUSY_MESSAGE)
            try:
                if key in self._load_index():
                    raise FSError("File already exists.")
                data = b""
                replicas = self._store_replicas(user, key, data)
                if not replicas:
                    raise FSError("No storage server is available.")
                entry = self._new_entry(user, file_name, key, data, replicas)
                update_json(INDEX_FILE, INDEX_LOCK, EMPTY_INDEX,
                            lambda d: d.setdefault("files", {}).__setitem__(key, entry))
                permissions.set_level(key, permission)
            finally:
                lock.release()
            return None

        return self._execute(session_id, "CREATE_FILE", file_name, func)

    def read_file(self, session_id, file_name):
        """Return the content of a file (str)."""
        validate_file_name(file_name)

        def func(session, ctx):
            user = session["username"]
            index = self._load_index()
            key = self._resolve(index, user, file_name)
            if key is None:
                raise FSError("File not found.")
            entry = index[key]
            ctx["target"] = key
            ctx["permission"] = permissions.get_level(key)
            permissions.enforce(user, entry["owner"], key, "read", "READ_FILE")
            data, repaired = storage.fetch(entry["owner"], key, entry["checksum"], SERVER_NAMES)
            if repaired:
                log_operation("system", "RECOVER_REPLICA", key, ctx["permission"],
                              "RECOVERED on " + ", ".join(repaired))
            return data.decode("utf-8")

        return self._execute(session_id, "READ_FILE", file_name, func)

    def validate_read(self, session_id, file_name, checksum):
        """Used on cache hits: verify read permission and that the cached copy is current.

        Returns True if the cached content with this checksum is still valid.
        Raises PermissionDenied if the user may not read the file.
        """
        session = self._require_session(session_id)
        user = session["username"]
        index = self._load_index()
        key = self._resolve(index, user, file_name)
        if key is None:
            return False
        entry = index[key]
        permissions.enforce(user, entry["owner"], key, "read", "READ_FILE")
        return entry["checksum"] == checksum

    def write_file(self, session_id, file_name, content):
        validate_file_name(file_name)
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the %dKB size limit." % (self.max_file_size // 1024))

        def func(session, ctx):
            user = session["username"]
            index = self._load_index()
            key = self._resolve(index, user, file_name)
            if key is None:
                raise FSError("File not found.")
            entry = index[key]
            ctx["target"] = key
            ctx["permission"] = permissions.get_level(key)
            permissions.enforce(user, entry["owner"], key, "write", "WRITE_FILE")
            lock = FileLock(key, self.operation_timeout)
            if not lock.acquire(0):
                raise FSError(BUSY_MESSAGE)
            try:
                replicas = self._store_replicas(entry["owner"], key, data)
                if not replicas:
                    raise FSError("No storage server is available.")

                def updater(d):
                    current = d.setdefault("files", {}).get(key)
                    if current is None:
                        raise FSError("File not found.")
                    current.update({
                        "size": len(data),
                        "checksum": storage.checksum(data),
                        "updated_at": _now(),
                        "replicas": replicas,
                    })

                update_json(INDEX_FILE, INDEX_LOCK, EMPTY_INDEX, updater)
            finally:
                lock.release()
            return None

        return self._execute(session_id, "WRITE_FILE", file_name, func)

    def delete_file(self, session_id, file_name):
        validate_file_name(file_name)

        def func(session, ctx):
            user = session["username"]
            index = self._load_index()
            key = self._resolve(index, user, file_name)
            if key is None:
                raise FSError("File not found.")
            entry = index[key]
            ctx["target"] = key
            ctx["permission"] = permissions.get_level(key)
            permissions.enforce(user, entry["owner"], key, "delete", "DELETE_FILE")
            lock = FileLock(key, self.operation_timeout)
            if not lock.acquire(0):
                raise FSError(BUSY_MESSAGE)
            try:
                for server in SERVER_NAMES:
                    storage.remove_replica(server, entry["owner"], key)
                update_json(INDEX_FILE, INDEX_LOCK, EMPTY_INDEX,
                            lambda d: d.setdefault("files", {}).pop(key, None))
                permissions.remove_level(key)
            finally:
                lock.release()
            return None

        return self._execute(session_id, "DELETE_FILE", file_name, func)

    def search_files(self, session_id, keyword):
        if not keyword:
            raise FSError("Keyword must not be empty.")

        def func(session, ctx):
            user = session["username"]
            ctx["target"] = keyword
            needle = keyword.lower()
            results = []
            index = self._load_index()
            for key in sorted(index):
                entry = index[key]
                if needle not in entry.get("file_name", "").lower():
                    continue
                level = permissions.get_level(key)
                results.append({
                    "key": key,
                    "owner": entry["owner"],
                    "file_name": entry["file_name"],
                    "permission": level,
                    "readable": permissions.is_allowed(user, entry["owner"], level, "read"),
                    "distribution": self._distribution(entry),
                })
            return results

        return self._execute(session_id, "SEARCH_FILE", keyword, func)

    def list_files(self, session_id, owner=None):
        if owner is not None and owner not in settings.load_users():
            raise FSError("Unknown user: %s" % owner)

        def func(session, ctx):
            target_owner = owner or session["username"]
            ctx["target"] = target_owner
            results = []
            index = self._load_index()
            for key in sorted(index):
                entry = index[key]
                if entry["owner"] != target_owner:
                    continue
                results.append({
                    "key": key,
                    "file_name": entry["file_name"],
                    "owner": entry["owner"],
                    "size": entry["size"],
                    "permission": permissions.get_level(key),
                    "distribution": self._distribution(entry),
                })
            return results

        return self._execute(session_id, "LIST_FILES", owner or "-", func)

    # ----------------------------------------------------- system management
    def integrity_check(self):
        """Verify every file on every replica, repair missing or corrupted copies."""
        results = []
        index = self._load_index()
        for key in sorted(index):
            entry = index[key]
            started = time.monotonic()
            states = storage.inspect(entry["owner"], key, entry["checksum"], SERVER_NAMES)
            statuses = {s: st for s, (st, _) in states.items()}
            good_servers = [s for s in SERVER_NAMES if states[s][0] == storage.STATE_OK]
            if not good_servers:
                results.append({"file": key, "replicas": statuses,
                                "consistency": "DATA LOST", "recovery_time": None})
                continue
            source = states[good_servers[0]][1]
            repaired = []
            for s in SERVER_NAMES:
                if statuses[s] != storage.STATE_OK and storage.write_replica(
                        s, entry["owner"], key, source):
                    repaired.append(s)
                    statuses[s] = storage.STATE_RECOVERED
            healthy = [s for s in SERVER_NAMES
                       if statuses[s] in (storage.STATE_OK, storage.STATE_RECOVERED)]
            if len(healthy) == len(SERVER_NAMES):
                consistency = "RECOVERED" if repaired else "CONSISTENT"
            else:
                consistency = "DEGRADED"
            recovery_time = round(time.monotonic() - started, 4) if repaired else None

            def updater(d, key=key, healthy=healthy):
                current = d.setdefault("files", {}).get(key)
                if current is not None:
                    current["replicas"] = healthy

            update_json(INDEX_FILE, INDEX_LOCK, EMPTY_INDEX, updater)
            results.append({"file": key, "replicas": statuses,
                            "consistency": consistency, "recovery_time": recovery_time})
        log_operation("system", "INTEGRITY_CHECK", "all", "-",
                      "checked %d files" % len(results))
        return results

    def system_status(self):
        index = self._load_index()
        servers = []
        for server in SERVER_NAMES:
            healthy = storage.is_healthy(server)
            servers.append({
                "server": server,
                "health": "HEALTHY" if healthy else "UNAVAILABLE",
                "files": storage.count_files(server) if healthy else 0,
            })
        files = []
        for key in sorted(index):
            entry = index[key]
            files.append({
                "key": key,
                "owner": entry["owner"],
                "size": entry["size"],
                "distribution": self._distribution(entry),
            })
        return {
            "clients": sessions.list_sessions(),
            "servers": servers,
            "files": files,
        }

    def get_config(self):
        return dict(self.system_config)

    def init_system(self):
        settings.ensure_layout()

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/); keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        settings.ensure_layout()
