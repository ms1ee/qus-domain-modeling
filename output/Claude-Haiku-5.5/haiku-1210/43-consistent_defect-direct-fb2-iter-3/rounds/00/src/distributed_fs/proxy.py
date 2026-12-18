"""Proxy server: coordinates sessions, permissions, locking, caching metadata and replicas."""
import time

from distributed_fs.auth import check_credentials
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock, acquire_or_raise
from distributed_fs.layout import cleanup_system, ensure_layout, init_system, load_system_config
from distributed_fs.logger import log_event
from distributed_fs.permissions import PermissionManager, normalize_level
from distributed_fs.session import SessionManager
from distributed_fs.storage import Storage, checksum, file_key, validate_file_name, byte_size

META_LOCK = "meta"
FILE_BUSY_MESSAGE = "File is being written by another process, please retry later."
SYSTEM_BUSY_MESSAGE = "System busy, please retry later."


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 60))
        self.max_file_size = int(self.system_config.get("max_file_size", 512000))
        self.storage = Storage(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self.permissions = PermissionManager()

    # ----- internal helpers -----
    def _meta(self):
        return acquire_or_raise(META_LOCK, self.timeout, 5.0, SYSTEM_BUSY_MESSAGE)

    def _file_lock(self, key):
        return acquire_or_raise(f"file_{key}", self.timeout, 0.0, FILE_BUSY_MESSAGE)

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    def _audited(self, username, operation, target, func):
        try:
            result = func()
        except FSError as exc:
            log_event(username, operation, target, "FAILURE", str(exc))
            raise
        log_event(username, operation, target, "SUCCESS")
        return result

    def _resolve(self, username, file_name):
        """Find the file: the current user's file first, then any other user's file."""
        index = self.storage.load_index()
        key = file_key(username, file_name)
        if key in index:
            return key, index[key]
        matches = [(k, m) for k, m in index.items() if m.get("name") == file_name]
        if not matches:
            raise FSError("File not found.")
        if len(matches) > 1:
            raise FSError(f"Ambiguous file name '{file_name}': multiple users own it.")
        return matches[0]

    def _check(self, username, owner, key, action):
        if not self.permissions.check(username, owner, key, action):
            raise FSError("Permission denied.")

    def _enqueue(self, session, key, operation):
        with self._meta():
            return self.storage.enqueue(key, session["client_id"], operation)

    def _finish(self, key, request_id, status):
        with self._meta():
            self.storage.update_queue(key, request_id, status)

    def _mutate(self, session, key, operation, work):
        request_id = self._enqueue(session, key, operation)
        try:
            with self._file_lock(key):
                result = work()
        except FSError as exc:
            status = "BUSY" if str(exc) == FILE_BUSY_MESSAGE else "FAILED"
            self._finish(key, request_id, status)
            raise
        except Exception:
            self._finish(key, request_id, "FAILED")
            raise
        self._finish(key, request_id, "COMPLETED")
        return result

    def _write_all(self, owner, key, content):
        """Write content to every available storage server. Returns the servers written."""
        written = []
        for server in self.storage.names:
            if not self.storage.is_available(server):
                continue
            try:
                self.storage.write_replica(server, owner, key, content)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _replica_state(self, server, owner, key):
        if not self.storage.is_available(server):
            return "OFFLINE"
        return "OK" if self.storage.replica_exists(server, owner, key) else "MISSING"

    def _read_verified(self, key, meta, repair):
        """Return verified content, recovering unavailable/corrupt replicas from good copies."""
        owner = meta["owner"]
        expected = meta.get("checksum")
        good = None
        broken = []
        for server in self.storage.names:
            if not self.storage.is_available(server):
                continue
            content = self.storage.read_replica(server, owner, key)
            if content is not None and (expected is None or checksum(content) == expected):
                if good is None:
                    good = content
            else:
                broken.append(server)
        if good is None:
            raise FSError("No valid replica available for this file.")
        if repair:
            for server in broken:
                try:
                    self.storage.write_replica(server, owner, key, good)
                    log_event("system", "REPLICA_RECOVERED", key, "SUCCESS", f"server={server}")
                except OSError:
                    pass
        return good

    def _verify(self, key, meta):
        owner = meta.get("owner", "")
        expected = meta.get("checksum")
        states = {}
        good = None
        for server in self.storage.names:
            if not self.storage.is_available(server):
                states[server] = "OFFLINE"
                continue
            content = self.storage.read_replica(server, owner, key)
            if content is None:
                states[server] = "MISSING"
            elif expected is not None and checksum(content) != expected:
                states[server] = "CORRUPT"
            else:
                states[server] = "OK"
                if good is None:
                    good = content
        if good is None:
            return states, "UNRECOVERABLE"
        for server, state in list(states.items()):
            if state in ("MISSING", "CORRUPT"):
                try:
                    self.storage.write_replica(server, owner, key, good)
                    states[server] = "RECOVERED"
                    log_event("system", "REPLICA_RECOVERED", key, "SUCCESS", f"server={server}")
                except OSError:
                    pass
        consistent = all(s in ("OK", "RECOVERED") for s in states.values() if s != "OFFLINE")
        return states, ("CONSISTENT" if consistent else "INCONSISTENT")

    # ----- session operations -----
    def login(self, username, password):
        try:
            check_credentials(username, password)
            session_id = self.sessions.create(username)
        except FSError as exc:
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_event(session["username"], "LOGOUT", "-", "SUCCESS")
        return "Logged out."

    # ----- file operations -----
    def create_file(self, session_id, file_name, permission="private"):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        level = normalize_level(permission)
        key = file_key(user, file_name)

        def work():
            def mutate():
                with self._meta():
                    if key in self.storage.load_index():
                        raise FSError("File already exists.")
                replicas = self._write_all(user, key, "")
                with self._meta():
                    index = self.storage.load_index()
                    index[key] = {
                        "owner": user,
                        "name": file_name,
                        "created": _now(),
                        "modified": _now(),
                        "size": 0,
                        "checksum": checksum(""),
                        "replicas": replicas,
                    }
                    self.storage.save_index(index)
                    self.permissions.set_level(key, level)
                return "File created successfully."
            return self._mutate(session, key, "CREATE", mutate)

        return self._audited(user, "CREATE_FILE", file_name, work)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)

        def work():
            key, meta = self._resolve(user, file_name)
            self._check(user, meta["owner"], key, "read")
            repair = not FileLock(f"file_{key}", self.timeout).is_locked()
            return self._read_verified(key, meta, repair)

        return self._audited(user, "READ_FILE", file_name, work)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)

        def work():
            if byte_size(content) > self.max_file_size:
                raise FSError("File exceeds the 500KB size limit.")
            key, meta = self._resolve(user, file_name)
            self._check(user, meta["owner"], key, "write")
            return self._mutate(session, key, "WRITE", lambda: self._do_write(key, meta["owner"], content))

        return self._audited(user, "WRITE_FILE", file_name, work)

    def _do_write(self, key, owner, content):
        replicas = self._write_all(owner, key, content)
        with self._meta():
            index = self.storage.load_index()
            entry = index.get(key)
            if entry is None:
                raise FSError("File not found.")
            entry.update(
                size=byte_size(content),
                checksum=checksum(content),
                replicas=replicas,
                modified=_now(),
            )
            index[key] = entry
            self.storage.save_index(index)
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)

        def work():
            key, meta = self._resolve(user, file_name)
            self._check(user, meta["owner"], key, "delete")
            return self._mutate(session, key, "DELETE", lambda: self._do_delete(key, meta["owner"]))

        return self._audited(user, "DELETE_FILE", file_name, work)

    def _do_delete(self, key, owner):
        for server in self.storage.names:
            if self.storage.is_available(server):
                self.storage.delete_replica(server, owner, key)
        with self._meta():
            index = self.storage.load_index()
            index.pop(key, None)
            self.storage.save_index(index)
            self.permissions.remove(key)
        return "File deleted successfully."

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]

        def work():
            index = self.storage.load_index()
            needle = keyword.lower()
            results = []
            for key, meta in sorted(index.items()):
                name = meta.get("name", "")
                if needle not in name.lower():
                    continue
                owner = meta.get("owner", "")
                if not self.permissions.allowed(user, owner, key, "read"):
                    continue
                locations = [
                    s for s in self.storage.names
                    if self.storage.is_available(s) and self.storage.replica_exists(s, owner, key)
                ]
                results.append({"key": key, "name": name, "owner": owner, "locations": locations})
            return results

        return self._audited(user, "SEARCH", keyword, work)

    def list_files(self, session_id, owner_name=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner_name or user

        def work():
            index = self.storage.load_index()
            rows = []
            for key, meta in sorted(index.items()):
                owner = meta.get("owner", "")
                if owner != target:
                    continue
                if not self.permissions.allowed(user, owner, key, "read"):
                    continue
                distribution = {s: self._replica_state(s, owner, key) for s in self.storage.names}
                rows.append({
                    "key": key,
                    "name": meta.get("name", key),
                    "owner": owner,
                    "permission": self.permissions.get_level(key),
                    "size": meta.get("size", 0),
                    "distribution": distribution,
                })
            return rows

        return self._audited(user, "LIST_FILES", target, work)

    def integrity(self, session_id):
        session = self._session(session_id)
        user = session["username"]

        def work():
            index = self.storage.load_index()
            results = []
            for key, meta in sorted(index.items()):
                try:
                    with self._file_lock(key):
                        states, status = self._verify(key, meta)
                except FSError:
                    states, status = {}, "BUSY"
                results.append({
                    "key": key,
                    "name": meta.get("name", key),
                    "owner": meta.get("owner", ""),
                    "states": states,
                    "status": status,
                })
            return results

        return self._audited(user, "INTEGRITY_CHECK", "all", work)

    # ----- system operations -----
    def status(self):
        index = self.storage.load_index()
        distribution = {s: 0 for s in self.storage.names}
        for key, meta in index.items():
            owner = meta.get("owner", "")
            for server in self.storage.names:
                if self.storage.is_available(server) and self.storage.replica_exists(server, owner, key):
                    distribution[server] += 1
        return {
            "servers": self.storage.server_status(),
            "active_sessions": self.sessions.count(),
            "max_clients": self.sessions.max_clients,
            "distribution": distribution,
            "total_files": len(index),
        }

    def config(self):
        return {
            "storage_server_count": len(self.storage.names),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.timeout),
        }

    def init_system(self):
        return init_system()

    def cleanup_system(self):
        return cleanup_system()
