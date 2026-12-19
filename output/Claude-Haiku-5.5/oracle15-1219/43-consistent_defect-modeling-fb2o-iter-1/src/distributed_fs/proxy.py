"""Proxy server: authentication, permission enforcement, concurrency control, redundancy and recovery."""

import os
import shutil
import time

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    READ_RETRY_ATTEMPTS,
    READ_RETRY_DELAY,
    SERVERS_DIR,
    TEMP_DIR,
    USERS_FILE,
    ensure_structure,
    load_system_config,
)
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json
from distributed_fs.logger import log_operation
from distributed_fs.metadata import FileIndex
from distributed_fs.permissions import is_allowed, normalize_permission
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager, checksum_of

BUSY_MESSAGE = "File is being written by another process. Please retry later."
QUEUE_LIMIT = 100


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _validate_name(file_name):
    if not isinstance(file_name, str) or not file_name.strip():
        raise FSError("Invalid file name.")
    name = file_name.strip()
    if name in (".", "..") or "/" in name or "\\" in name or "\x00" in name:
        raise FSError("Invalid file name.")
    return name


def _first_good(states):
    for state, data in states.values():
        if state == "ok":
            return data
    return None


class Proxy:
    """Single entry point used by client processes."""

    def __init__(self):
        ensure_structure()
        self.system_config = load_system_config()
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.index = FileIndex()
        self.sessions = SessionManager(self.system_config["max_clients"])

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in or session expired.")
        return session

    def _resolve(self, user, file_name):
        data = self.index.read()
        identifier = self.index.resolve(user, file_name, data)
        if identifier is None:
            raise FSError("File not found.")
        return identifier, data[identifier]

    def _check(self, user, identifier, record, operation):
        allowed = is_allowed(user, record["owner"], record["permission"], operation)
        log_operation(
            user,
            f"PERMISSION_CHECK({operation.upper()})",
            identifier,
            record["permission"],
            "GRANTED" if allowed else "DENIED",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _lock_for(self, identifier):
        return FileLock(os.path.join(TEMP_DIR, f"{identifier}.lock"),
                        self.system_config["operation_timeout"])

    def _append_queue(self, identifier, client_id, operation):
        path = os.path.join(TEMP_DIR, f"queue_{identifier}.json")
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append({
            "client_id": client_id,
            "request_timestamp": _now(),
            "operation": operation,
            "target_file": identifier,
        })
        write_json(path, entries[-QUEUE_LIMIT:])

    def _load_intact(self, identifier):
        """Return content from an intact replica, repairing damaged copies when possible."""
        for attempt in range(READ_RETRY_ATTEMPTS):
            record = self.index.read().get(identifier)
            if record is None:
                raise FSError("File not found.")
            states = self.storage.scan(record["owner"], identifier, record["checksum"])
            good = _first_good(states)
            if good is not None:
                self._repair(identifier, record["owner"], record["checksum"], good, states)
                return good
            if attempt < READ_RETRY_ATTEMPTS - 1:
                time.sleep(READ_RETRY_DELAY)
        raise FSError("No intact replica is available for this file.")

    def _repair(self, identifier, owner, expected_checksum, good, states):
        """Restore missing or corrupt replicas from an intact copy. Returns repaired servers."""
        targets = [s for s, (state, _) in states.items()
                   if state in ("missing", "corrupt") and self.storage.is_healthy(s)]
        if not targets:
            return []
        lock = self._lock_for(identifier)
        if not lock.acquire():
            return []
        repaired = []
        try:
            current = self.index.read().get(identifier)
            if current is None or current.get("checksum") != expected_checksum:
                return []
            for server in targets:
                try:
                    self.storage.write_replica(server, owner, identifier, good)
                    repaired.append(server)
                except OSError:
                    continue
        finally:
            lock.release()
        if repaired:
            log_operation("system", "RECOVER_REPLICA", identifier, "-",
                          f"RESTORED on {', '.join(repaired)}")
        return repaired

    # ------------------------------------------------------------ session ops

    def login(self, username, password, client_id):
        users = read_json(USERS_FILE, {})
        record = users.get(username) if isinstance(users, dict) else None
        if not isinstance(record, dict):
            log_operation(username, "LOGIN_FAILED", "-", "-", "Unknown username")
            raise FSError("Login failed: unknown username.")
        if record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "-", "Incorrect password")
            raise FSError("Login failed: incorrect password.")
        try:
            session_id = self.sessions.create(username, client_id)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "-", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "-", "SUCCESS")

    # -------------------------------------------------------------- file ops

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        level = normalize_permission(permission)
        identifier = None
        try:
            name = _validate_name(file_name)
            if level is None:
                raise FSError("Invalid permission. Use writable, readonly, or private.")
            identifier = FileIndex.make_identifier(user, name)
            lock = self._lock_for(identifier)
            if not lock.acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                if identifier in self.index.read():
                    raise FSError("File already exists.")
                data = b""
                replicas = self.storage.write_all(user, identifier, data)
                now = _now()
                record = {
                    "file_name": name,
                    "owner": user,
                    "permission": level,
                    "created_at": now,
                    "modified_at": now,
                    "size": 0,
                    "checksum": checksum_of(data),
                    "replicas": replicas,
                }
                self.index.update(lambda index: index.__setitem__(identifier, record))
                self._append_queue(identifier, session["client_id"], "CREATE")
            finally:
                lock.release()
        except FSError as exc:
            log_operation(user, "CREATE_FILE", identifier or file_name, level, f"FAILED: {exc}")
            raise
        log_operation(user, "CREATE_FILE", identifier, level, "SUCCESS")

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        identifier = None
        level = None
        try:
            identifier, record = self._resolve(user, file_name)
            level = record["permission"]
            self._check(user, identifier, record, "read")
            data = self._load_intact(identifier)
        except FSError as exc:
            log_operation(user, "READ_FILE", identifier or file_name, level, f"FAILED: {exc}")
            raise
        log_operation(user, "READ_FILE", identifier, level, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        identifier = None
        level = None
        try:
            identifier, record = self._resolve(user, file_name)
            level = record["permission"]
            self._check(user, identifier, record, "write")
            data = (content or "").encode("utf-8")
            if len(data) > self.system_config["max_file_size"]:
                raise FSError("File exceeds the 500KB size limit.")
            lock = self._lock_for(identifier)
            if not lock.acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                current = self.index.read().get(identifier)
                if current is None:
                    raise FSError("File not found.")
                replicas = self.storage.write_all(current["owner"], identifier, data)
                digest = checksum_of(data)
                now = _now()

                def mutate(index):
                    rec = index.get(identifier)
                    if rec is None:
                        raise FSError("File not found.")
                    rec.update(size=len(data), checksum=digest, replicas=replicas, modified_at=now)

                self.index.update(mutate)
                self._append_queue(identifier, session["client_id"], "WRITE")
            finally:
                lock.release()
        except FSError as exc:
            log_operation(user, "WRITE_FILE", identifier or file_name, level, f"FAILED: {exc}")
            raise
        log_operation(user, "WRITE_FILE", identifier, level, "SUCCESS")

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        identifier = None
        level = None
        try:
            identifier, record = self._resolve(user, file_name)
            level = record["permission"]
            self._check(user, identifier, record, "delete")
            lock = self._lock_for(identifier)
            if not lock.acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                current = self.index.read().get(identifier)
                if current is None:
                    raise FSError("File not found.")
                self.storage.remove_all(current["owner"], identifier)
                self.index.update(lambda index: index.pop(identifier, None))
                self._append_queue(identifier, session["client_id"], "DELETE")
            finally:
                lock.release()
        except FSError as exc:
            log_operation(user, "DELETE_FILE", identifier or file_name, level, f"FAILED: {exc}")
            raise
        log_operation(user, "DELETE_FILE", identifier, level, "SUCCESS")

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = (keyword or "").lower()
        results = []
        for identifier, record in sorted(self.index.read().items()):
            if not isinstance(record, dict) or needle not in record.get("file_name", "").lower():
                continue
            if not is_allowed(user, record["owner"], record["permission"], "read"):
                continue
            locations = [s for s in self.storage.server_names
                         if self.storage.replica_exists(record["owner"], identifier, s)]
            results.append({
                "identifier": identifier,
                "file_name": record["file_name"],
                "owner": record["owner"],
                "permission": record["permission"],
                "locations": locations,
            })
        log_operation(user, "SEARCH_FILE", keyword, "-", f"{len(results)} match(es)")
        return results

    def list_files(self, session_id):
        session = self._session(session_id)
        user = session["username"]
        results = []
        total = len(self.storage.server_names)
        for identifier, record in sorted(self.index.read().items()):
            if not isinstance(record, dict) or record.get("owner") != user:
                continue
            locations = [s for s in self.storage.server_names
                         if self.storage.replica_exists(user, identifier, s)]
            results.append({
                "identifier": identifier,
                "file_name": record["file_name"],
                "permission": record["permission"],
                "size": record.get("size", 0),
                "locations": locations,
                "replica_status": f"{len(locations)}/{total} replicas available ({', '.join(locations) or 'none'})",
            })
        log_operation(user, "LIST_FILES", "-", "-", f"{len(results)} file(s)")
        return results

    def integrity_check(self, session_id):
        session = self._session(session_id)
        user = session["username"]
        results = []
        for identifier, record in sorted(self.index.read().items()):
            if not isinstance(record, dict):
                continue
            states = self.storage.scan(record["owner"], identifier, record["checksum"])
            good = _first_good(states)
            repaired = []
            if good is not None:
                repaired = self._repair(identifier, record["owner"], record["checksum"], good, states)
            labels = {server: state for server, (state, _) in states.items()}
            if all(state == "ok" for state in labels.values()):
                outcome = "CONSISTENT"
            elif good is None:
                outcome = "LOST (no intact replica)"
            elif repaired:
                outcome = "REPAIRED"
            else:
                outcome = "INCONSISTENT"
            results.append({
                "identifier": identifier,
                "states": labels,
                "result": outcome,
                "repaired": repaired,
            })
        log_operation(user, "INTEGRITY_CHECK", "-", "-", f"{len(results)} file(s) checked")
        return results

    # ----------------------------------------------------------- system ops

    def status(self):
        servers = self.storage.health_report()
        index = self.index.read()
        distribution = {s: 0 for s in self.storage.server_names}
        for identifier, record in index.items():
            if not isinstance(record, dict):
                continue
            for server in self.storage.server_names:
                if self.storage.replica_exists(record["owner"], identifier, server):
                    distribution[server] += 1
        active = self.sessions.active()
        return {
            "active_sessions": len(active),
            "max_clients": self.system_config["max_clients"],
            "servers": servers,
            "distribution": distribution,
            "file_count": len(index),
        }

    def config(self):
        return {
            "storage_servers": len(self.storage.server_names),
            "max_clients": self.system_config["max_clients"],
            "cache_capacity": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def init_system(self):
        ensure_structure()
        log_operation("system", "INIT_SYSTEM", "-", "-", "SUCCESS")

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/, keeping config/ files."""
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                path = os.path.join(base, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_structure()
        self.index.update(lambda index: index.clear())
        log_operation("system", "CLEANUP", "-", "-", "SUCCESS")
