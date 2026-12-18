"""Proxy server: the entry point through which clients reach storage."""

import contextlib
import os
import re
import time

from distributed_fs import catalog, config, op_queue, permissions, session_store
from distributed_fs.locking import FileLock, LockBusyError
from distributed_fs.logger import log_operation
from distributed_fs.storage import StorageError, StorageManager, checksum

BUSY_MESSAGE = "File is being written by another process. Please retry later."
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class ProxyError(Exception):
    """Error reported to the user; the message is shown verbatim."""


class Proxy:
    def __init__(self):
        config.ensure_config()
        self.system_config = config.load_system_config()
        self.storage = StorageManager(self.system_config["servers"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.lock_timeout = float(self.system_config["lock_timeout"])
        self.operation_timeout = float(self.system_config["operation_timeout"])

    # ----------------------------------------------------------------- helpers

    def _session(self, session_id):
        sess = session_store.get_session(session_id) if session_id else None
        if sess is None:
            raise ProxyError("Not logged in. Please log in first.")
        return sess

    @staticmethod
    def _log(sess, operation, target, result, details=""):
        log_operation(sess["username"], sess["client_id"], operation, target, result, details)

    def _enqueue(self, sess, identifier, operation):
        """Record the request in the operation queue file under temp/."""
        try:
            op_queue.record_operation(identifier, sess["client_id"], operation,
                                      sess["username"])
        except (OSError, LockBusyError):
            pass

    @staticmethod
    def _validate_name(name):
        if not name or not NAME_PATTERN.match(name):
            raise ProxyError("Invalid file name. Use up to 64 letters, digits, '.', '_' or '-'.")

    @contextlib.contextmanager
    def _file_lock(self, identifier, exclusive):
        lock = FileLock(identifier, exclusive=exclusive, timeout=self.lock_timeout,
                        stale_after=self.operation_timeout)
        try:
            lock.acquire()
        except LockBusyError:
            raise ProxyError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _write_replicas(self, owner, identifier, data):
        try:
            return self.storage.write_replicas(owner, identifier, data)
        except StorageError as exc:
            raise ProxyError(str(exc))

    def _find(self, sess, file_name):
        """Resolve a file name to (identifier, record): own file first, then others'."""
        user = sess["username"]
        cat = catalog.read_catalog()
        identifier = "%s_%s" % (user, file_name)
        if identifier in cat:
            return identifier, cat[identifier]
        matches = sorted(i for i, rec in cat.items() if rec.get("name") == file_name)
        if not matches:
            raise ProxyError("File not found.")
        for match in matches:
            level = permissions.get_permission(match)
            if permissions.is_allowed(user, cat[match]["owner"], level, "read"):
                return match, cat[match]
        return matches[0], cat[matches[0]]

    def _authorize(self, sess, identifier, record, operation):
        level = permissions.get_permission(identifier)
        allowed = permissions.is_allowed(sess["username"], record["owner"], level, operation)
        self._log(sess, "PERMISSION_CHECK", identifier,
                  "GRANTED" if allowed else "DENIED",
                  "permission=%s; operation=%s" % (level, operation))
        if not allowed:
            raise ProxyError("Permission denied.")

    # --------------------------------------------------------------- sessions

    def login(self, username, password):
        """Authenticate and register a session; return the session id."""
        users = config.load_users()
        client_id = "client_%d" % os.getpid()
        if username not in users or users[username] != password:
            log_operation(username or "-", client_id, "LOGIN_FAILED", "-", "FAILED",
                          "invalid credentials")
            raise ProxyError("Invalid username or password.")
        try:
            session_id = session_store.add_session(username, client_id, self.max_clients)
        except LockBusyError:
            raise ProxyError("Session registry is busy. Please retry later.")
        if session_id is None:
            log_operation(username, client_id, "LOGIN_FAILED", "-", "FAILED",
                          "maximum clients reached")
            raise ProxyError("Maximum number of clients reached.")
        log_operation(username, client_id, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        sess = session_store.get_session(session_id) if session_id else None
        if sess is None:
            return
        session_store.remove_session(session_id)
        log_operation(sess["username"], sess["client_id"], "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------ file ops

    def create_file(self, session_id, file_name, permission):
        sess = self._session(session_id)
        self._validate_name(file_name)
        try:
            level = permissions.normalize_level(permission)
        except ValueError:
            raise ProxyError("Invalid permission. Use writable, readonly, or private.")
        user = sess["username"]
        identifier = "%s_%s" % (user, file_name)
        self._enqueue(sess, identifier, "CREATE")
        with self._file_lock(identifier, exclusive=True):
            if catalog.get_record(identifier) is not None:
                raise ProxyError("File already exists.")
            written = self._write_replicas(user, identifier, b"")
            now = time.time()
            catalog.put_record(identifier, {
                "name": file_name,
                "owner": user,
                "created": now,
                "modified": now,
                "size": 0,
                "checksum": checksum(b""),
                "replicas": written,
            })
            permissions.set_permission(identifier, level)
        self._log(sess, "CREATE_FILE", identifier, "SUCCESS", "permission=%s" % level)

    def read_file(self, session_id, file_name):
        sess = self._session(session_id)
        self._validate_name(file_name)
        identifier, record = self._find(sess, file_name)
        self._enqueue(sess, identifier, "READ")
        self._authorize(sess, identifier, record, "read")
        with self._file_lock(identifier, exclusive=False):
            record = catalog.get_record(identifier)
            if record is None:
                raise ProxyError("File not found.")
            owner, expected = record["owner"], record["checksum"]
            data = self.storage.read_valid(owner, identifier, expected)
            if data is None:
                raise ProxyError("No valid replica is available for this file.")
            repaired = self.storage.heal(owner, identifier, expected)
            if repaired:
                self._log(sess, "REPLICA_RECOVERED", identifier, "SUCCESS",
                          "servers=%s" % ",".join(repaired))
        self._log(sess, "READ_FILE", identifier, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        sess = self._session(session_id)
        self._validate_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise ProxyError("File exceeds the maximum size of 500KB.")
        identifier, record = self._find(sess, file_name)
        self._enqueue(sess, identifier, "WRITE")
        self._authorize(sess, identifier, record, "write")
        with self._file_lock(identifier, exclusive=True):
            record = catalog.get_record(identifier)
            if record is None:
                raise ProxyError("File not found.")
            written = self._write_replicas(record["owner"], identifier, data)
            record["size"] = len(data)
            record["checksum"] = checksum(data)
            record["modified"] = time.time()
            record["replicas"] = written
            catalog.put_record(identifier, record)
        self._log(sess, "WRITE_FILE", identifier, "SUCCESS", "size=%d" % len(data))

    def delete_file(self, session_id, file_name):
        sess = self._session(session_id)
        self._validate_name(file_name)
        identifier, record = self._find(sess, file_name)
        self._enqueue(sess, identifier, "DELETE")
        self._authorize(sess, identifier, record, "delete")
        with self._file_lock(identifier, exclusive=True):
            record = catalog.get_record(identifier)
            if record is None:
                raise ProxyError("File not found.")
            self.storage.delete_replicas(record["owner"], identifier)
            catalog.delete_record(identifier)
            permissions.remove_permission(identifier)
        self._log(sess, "DELETE_FILE", identifier, "SUCCESS")

    def search_files(self, session_id, keyword):
        sess = self._session(session_id)
        user = sess["username"]
        kw = (keyword or "").lower()
        cat = catalog.read_catalog()
        located = self.storage.scan()
        results = []
        for identifier in sorted(cat):
            rec = cat[identifier]
            name = rec.get("name", "")
            if kw not in name.lower() and kw not in identifier.lower():
                continue
            level = permissions.get_permission(identifier)
            if not permissions.is_allowed(user, rec["owner"], level, "read"):
                continue
            results.append({
                "file": identifier,
                "name": name,
                "owner": rec["owner"],
                "locations": located.get(identifier, []),
            })
        self._log(sess, "SEARCH_FILES", kw or "*", "SUCCESS", "matches=%d" % len(results))
        return results

    def list_files(self, session_id, owner=None):
        sess = self._session(session_id)
        user = sess["username"]
        target = owner or user
        cat = catalog.read_catalog()
        located = self.storage.scan()
        items = []
        for identifier in sorted(cat):
            rec = cat[identifier]
            if rec.get("owner") != target:
                continue
            level = permissions.get_permission(identifier)
            if not permissions.is_allowed(user, rec["owner"], level, "read"):
                continue
            items.append({
                "file": identifier,
                "name": rec.get("name", ""),
                "owner": rec["owner"],
                "permission": level,
                "size": rec.get("size", 0),
                "locations": located.get(identifier, []),
            })
        self._log(sess, "LIST_FILES", target, "SUCCESS", "files=%d" % len(items))
        return items

    def integrity_check(self, session_id):
        sess = self._session(session_id)
        results = []
        for identifier in sorted(catalog.read_catalog()):
            try:
                with self._file_lock(identifier, exclusive=True):
                    record = catalog.get_record(identifier)
                    if record is None:
                        continue
                    owner, expected = record["owner"], record["checksum"]
                    states = self.storage.replica_states(owner, identifier, expected)
                    repaired = []
                    if any(state != "OK" for state in states.values()):
                        repaired = self.storage.heal(owner, identifier, expected)
                        if repaired:
                            states = self.storage.replica_states(owner, identifier, expected)
            except ProxyError:
                results.append({"file": identifier, "busy": True, "replicas": {},
                                "repaired": [], "consistent": False})
                continue
            results.append({
                "file": identifier,
                "busy": False,
                "replicas": states,
                "repaired": repaired,
                "consistent": all(state == "OK" for state in states.values()),
            })
        self._log(sess, "INTEGRITY_CHECK", "-", "SUCCESS", "files=%d" % len(results))
        return results

    # ------------------------------------------------------------- system

    def system_status(self):
        located = self.storage.scan()
        cat = catalog.read_catalog()
        distribution = {ident: located.get(ident, []) for ident in sorted(cat)}
        return {
            "active_sessions": session_store.count_active(),
            "max_clients": self.max_clients,
            "servers": self.storage.health(),
            "distribution": distribution,
        }

    def get_config(self):
        return {
            "storage_servers": len(self.storage.servers),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }

    def initialize(self):
        config.ensure_config()

    def cleanup_system(self):
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            config.clear_directory(directory)
        config.ensure_config()
