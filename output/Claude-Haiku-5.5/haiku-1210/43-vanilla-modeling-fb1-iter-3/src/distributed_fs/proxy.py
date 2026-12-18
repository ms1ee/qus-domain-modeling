"""Proxy server: authentication, session management, permission enforcement,
concurrency control, replication, and routing of file operations to storage servers."""

import os
import shutil
from contextlib import contextmanager

from distributed_fs.auth import authenticate
from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    ensure_directories,
    load_system_config,
    now_iso,
)
from distributed_fs.errors import DFSError
from distributed_fs.locking import ResourceLock
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import enqueue_request, mark_request
from distributed_fs.permissions import check_access, has_access, is_valid_mode
from distributed_fs.session import SessionManager
from distributed_fs.storage import OK, RECOVERED, StorageCluster, sha256_hex

BUSY_MESSAGE = "File is being written by another process, please retry later."
INVALID_NAME_CHARS = set('/\\:*?"<>|')


def validate_file_name(file_name):
    if (not file_name or len(file_name) > 255 or file_name in (".", "..")
            or any(ch in INVALID_NAME_CHARS or ord(ch) < 32 for ch in file_name)):
        raise DFSError("Invalid file name.")


class Proxy:
    """Central proxy in front of the storage servers."""

    def __init__(self):
        ensure_directories()
        self.system_config = load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(self.system_config["storage_servers"], self.timeout)
        self.sessions = SessionManager(int(self.system_config["max_clients"]), self.timeout)

    # ----- helpers -------------------------------------------------------------

    @staticmethod
    def _client_id():
        return f"client_{os.getpid()}"

    def _require_session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise DFSError("Not logged in. Please login first.")
        return session["username"]

    @contextmanager
    def _write_lock(self, file_id):
        lock = ResourceLock(f"file_{file_id}", self._client_id(), self.timeout)
        if not lock.acquire():
            raise DFSError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _resolve(self, user, file_name, index):
        own = f"{user}_{file_name}"
        if own in index:
            return own
        for file_id in sorted(index):
            if index[file_id].get("file_name") == file_name:
                return file_id
        return None

    def _lookup(self, user, file_name):
        index = self.storage.load_index()
        file_id = self._resolve(user, file_name, index)
        if file_id is None:
            raise DFSError("File not found.")
        return file_id, index[file_id]

    def _deny(self, user, operation, file_id, mode):
        log_operation(user, operation, target=file_id, result="DENIED",
                      permission=mode, verification="FAIL")
        raise DFSError("Permission denied.")

    def _finish(self, file_id, request_id, status):
        try:
            mark_request(file_id, request_id, self._client_id(), status, self.timeout)
        except DFSError:
            pass

    def _tracked(self, user, log_op, file_id, action, mode):
        """Run an operation through the operation queue and record its outcome."""
        request_id = enqueue_request(file_id, self._client_id(), user, log_op, self.timeout)
        try:
            result = action()
        except DFSError as error:
            self._finish(file_id, request_id, "failed")
            log_operation(user, log_op, target=file_id, result=f"FAILED: {error.message}",
                          permission=mode, verification="PASS")
            raise
        self._finish(file_id, request_id, "completed")
        log_operation(user, log_op, target=file_id, result="SUCCESS",
                      permission=mode, verification="PASS")
        return result

    def _try_recover(self, user, owner, file_id, digest):
        """Opportunistically restore broken replicas if no writer holds the file."""
        lock = ResourceLock(f"file_{file_id}", self._client_id(), self.timeout)
        if not lock.acquire():
            return []
        try:
            statuses, good = self.storage.inspect(owner, file_id, digest)
            if good is None:
                return []
            repaired = self.storage.repair(owner, file_id, good, statuses)
            if repaired:
                log_operation(user, "RECOVER_FILE", target=file_id,
                              result="RECOVERED: " + ",".join(repaired))
            return repaired
        finally:
            lock.release()

    def _check_entry(self, user, file_id, entry):
        owner = entry["owner_id"]
        statuses, good = self.storage.inspect(owner, file_id, entry["sha256"])
        recovered = []
        if good is not None and any(status != OK for status in statuses.values()):
            recovered = self.storage.repair(owner, file_id, good, statuses)
            for sid in recovered:
                statuses[sid] = RECOVERED
            if recovered:
                log_operation(user, "RECOVER_FILE", target=file_id,
                              result="RECOVERED: " + ",".join(recovered))
        consistent = good is not None and all(s in (OK, RECOVERED) for s in statuses.values())
        return {
            "file_id": file_id,
            "file_name": entry["file_name"],
            "owner_id": owner,
            "replicas": statuses,
            "recovered": recovered,
            "consistent": consistent,
        }

    # ----- session operations --------------------------------------------------

    def login(self, username, password):
        ok, _reason = authenticate(username, password)
        if not ok:
            log_operation(username, "LOGIN_FAILED", target=username, result="FAILED",
                          verification="FAIL")
            raise DFSError("Login failed: invalid username or password.")
        try:
            session_id = self.sessions.register(self._client_id(), username)
        except DFSError as error:
            log_operation(username, "LOGIN_REJECTED", target=self._client_id(),
                          result=f"REJECTED: {error.message}")
            raise
        log_operation(username, "LOGIN_SUCCESS", target=self._client_id(), result="SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            return
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", target=session.get("client_id"),
                      result="SUCCESS")

    # ----- file operations -----------------------------------------------------

    def create_file(self, session_id, file_name, permission):
        user = self._require_session(session_id)
        validate_file_name(file_name)
        if not is_valid_mode(permission):
            raise DFSError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = f"{user}_{file_name}"

        def action():
            with self._write_lock(file_id):
                if file_id in self.storage.load_index():
                    raise DFSError("File already exists.")
                data = b""
                self.storage.write_replicas(user, file_id, data)
                stamp = now_iso()
                entry = {
                    "file_id": file_id,
                    "file_name": file_name,
                    "owner_id": user,
                    "mode": permission,
                    "size": 0,
                    "sha256": sha256_hex(data),
                    "created_at": stamp,
                    "updated_at": stamp,
                }
                self.storage.update_index(lambda index: index.__setitem__(file_id, entry))

        self._tracked(user, "CREATE_FILE", file_id, action, permission)

    def read_file(self, session_id, file_name):
        user = self._require_session(session_id)
        validate_file_name(file_name)
        file_id, entry = self._lookup(user, file_name)
        owner = entry["owner_id"]
        mode = entry["mode"]
        digest = entry["sha256"]
        if not check_access(user, "read", file_id, owner, mode):
            self._deny(user, "READ_FILE", file_id, mode)

        def action():
            statuses, data = self.storage.inspect(owner, file_id, digest)
            if data is None:
                raise DFSError("No consistent replica is available for this file.")
            if any(status != OK for status in statuses.values()):
                self._try_recover(user, owner, file_id, digest)
            return data.decode("utf-8", errors="replace")

        return self._tracked(user, "READ_FILE", file_id, action, mode)

    def write_file(self, session_id, file_name, content):
        user = self._require_session(session_id)
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise DFSError("File size exceeds the 500KB limit.")
        file_id, entry = self._lookup(user, file_name)
        owner = entry["owner_id"]
        mode = entry["mode"]
        if not check_access(user, "write", file_id, owner, mode):
            self._deny(user, "WRITE_FILE", file_id, mode)

        def action():
            with self._write_lock(file_id):
                if file_id not in self.storage.load_index():
                    raise DFSError("File not found.")
                self.storage.write_replicas(owner, file_id, data)
                digest = sha256_hex(data)
                stamp = now_iso()

                def mutate(index):
                    if file_id in index:
                        index[file_id].update(size=len(data), sha256=digest, updated_at=stamp)

                self.storage.update_index(mutate)

        self._tracked(user, "WRITE_FILE", file_id, action, mode)

    def delete_file(self, session_id, file_name):
        user = self._require_session(session_id)
        validate_file_name(file_name)
        file_id, entry = self._lookup(user, file_name)
        owner = entry["owner_id"]
        mode = entry["mode"]
        if not check_access(user, "delete", file_id, owner, mode):
            self._deny(user, "DELETE_FILE", file_id, mode)

        def action():
            with self._write_lock(file_id):
                if file_id not in self.storage.load_index():
                    raise DFSError("File not found.")
                self.storage.remove_replicas(owner, file_id)
                self.storage.update_index(lambda index: index.pop(file_id, None))

        self._tracked(user, "DELETE_FILE", file_id, action, mode)

    def search(self, session_id, keyword):
        user = self._require_session(session_id)
        keyword = (keyword or "").strip()
        if not keyword:
            raise DFSError("Search keyword is required.")
        index = self.storage.load_index()
        results = []
        for file_id in sorted(index):
            entry = index[file_id]
            if keyword.lower() not in entry["file_name"].lower():
                continue
            if not has_access(user, "read", entry["owner_id"], entry["mode"]):
                continue
            results.append({
                "file_id": file_id,
                "file_name": entry["file_name"],
                "owner_id": entry["owner_id"],
                "mode": entry["mode"],
                "locations": self.storage.locations(entry["owner_id"], file_id),
            })
        log_operation(user, "SEARCH", target=keyword, result=f"{len(results)} match(es)")
        return results

    def list_files(self, session_id):
        user = self._require_session(session_id)
        index = self.storage.load_index()
        rows = []
        for file_id in sorted(index):
            entry = index[file_id]
            if entry["owner_id"] != user:
                continue
            statuses, _good = self.storage.inspect(user, file_id, entry["sha256"])
            rows.append({
                "file_id": file_id,
                "file_name": entry["file_name"],
                "owner_id": user,
                "mode": entry["mode"],
                "size": entry.get("size", 0),
                "distribution": statuses,
            })
        log_operation(user, "LIST_FILES", target="-", result=f"{len(rows)} file(s)")
        return rows

    def integrity_check(self, session_id):
        user = self._require_session(session_id)
        report = []
        index = self.storage.load_index()
        for file_id in sorted(index):
            entry = index[file_id]
            try:
                with self._write_lock(file_id):
                    report.append(self._check_entry(user, file_id, entry))
            except DFSError as error:
                report.append({"file_id": file_id, "file_name": entry["file_name"],
                               "error": error.message})
        log_operation(user, "INTEGRITY_CHECK", target="*", result=f"{len(report)} file(s) checked")
        return report

    # ----- system operations ---------------------------------------------------

    def status(self):
        index = self.storage.load_index()
        servers = self.storage.health_report()
        distribution = {sid: 0 for sid in servers}
        for file_id, entry in index.items():
            for sid in servers:
                if self.storage.has_replica(sid, entry["owner_id"], file_id):
                    distribution[sid] += 1
        return {
            "active_sessions": self.sessions.active(),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "distribution": distribution,
            "file_count": len(index),
        }

    def config_info(self):
        return {
            "storage_servers": list(self.system_config["storage_servers"]),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.timeout,
        }

    def init_system(self):
        ensure_directories()

    def cleanup_system(self):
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
        self.storage.update_index(lambda index: index.clear())
        ensure_directories()
