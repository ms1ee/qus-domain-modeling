"""Proxy server: coordinates sessions, permissions, locking and storage."""

import datetime
import os
import shutil

from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    ensure_directories,
    load_system_config,
)
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import complete_entry, enqueue
from distributed_fs.permissions import (
    OP_DELETE,
    OP_READ,
    OP_WRITE,
    is_allowed,
    normalize_permission,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import (
    STATE_OK,
    StorageManager,
    compute_checksum,
    find_file,
    make_identifier,
)

INVALID_NAME_CHARS = set('/\\:*?"<>|')
MAX_NAME_LENGTH = 100
BUSY_MESSAGE = "File is being written by another process, please retry later."


def now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def validate_file_name(file_name):
    if (
        not file_name
        or len(file_name) > MAX_NAME_LENGTH
        or file_name.startswith(".")
        or file_name.endswith(".tmp")
        or any(ch in INVALID_NAME_CHARS for ch in file_name)
    ):
        raise FSError("Invalid file name.")


class Proxy:
    """The proxy server. Clients talk to it through these methods."""

    def __init__(self):
        raw = load_system_config()
        self.system_config = {
            "cache_size": int(raw["cache_size"]),
            "max_clients": int(raw["max_clients"]),
            "operation_timeout": int(raw["operation_timeout"]),
            "storage_servers": [str(s) for s in raw["storage_servers"]],
            "replica_count": int(raw["replica_count"]),
            "max_file_size": int(raw["max_file_size"]),
        }
        ensure_directories(self.system_config["storage_servers"])
        self.timeout = self.system_config["operation_timeout"]
        self.storage = StorageManager(
            self.system_config["storage_servers"],
            self.system_config["replica_count"],
            self.timeout,
        )
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)

    # ----- helpers ----------------------------------------------------------
    def _require_session(self, session_id):
        session = self.sessions.get_session(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    def _resolve(self, username, file_name, operation):
        """Find the file and check permission, logging the verification."""
        found = find_file(self.storage.get_metadata(), username, file_name)
        if found is None:
            raise FSError("File not found.")
        ident, record = found
        level = record["permission"]
        allowed = is_allowed(operation, username, record["owner"], level)
        log_operation(
            username,
            "PERMISSION_CHECK",
            ident,
            "GRANTED" if allowed else "DENIED",
            f"operation={operation}; permission={level}",
        )
        if not allowed:
            raise FSError("Permission denied.")
        return ident, record

    def _load_verified(self, record):
        owner = record["owner"]
        name = record["file_name"]
        expected = record["checksum"]
        data = self.storage.read_valid(owner, name, expected)
        if data is None:
            raise FSError("File content is unavailable: no valid replica found.")
        repaired = self.storage.repair_replicas(owner, name, expected, data)
        if repaired:
            log_operation("system", "RECOVER", record["identifier"], "SUCCESS",
                          f"repaired={','.join(repaired)}")
        return data

    def _run_exclusive(self, ident, client_id, operation, action):
        """Run a write-type action while holding the exclusive file lock."""
        entry_id = enqueue(ident, client_id, operation, self.timeout)
        lock = FileLock(f"file_{ident}", self.timeout)
        if not lock.acquire(shared=False, wait=0):
            complete_entry(ident, entry_id, "rejected", self.timeout)
            raise FSError(BUSY_MESSAGE)
        try:
            action()
        except Exception:
            complete_entry(ident, entry_id, "failed", self.timeout)
            raise
        finally:
            lock.release()
        complete_entry(ident, entry_id, "completed", self.timeout)

    # ----- session operations ----------------------------------------------
    def login(self, username, password, client_id):
        if not self.sessions.authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", None, "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.create_session(username, client_id)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", None, "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.remove_session(session_id)
        log_operation(session["username"], "LOGOUT", None, "SUCCESS")

    # ----- file operations --------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        level = None
        try:
            validate_file_name(file_name)
            level = normalize_permission(permission)
            ident = make_identifier(user, file_name)

            def mutate(meta):
                if ident in meta["files"]:
                    raise FSError("File already exists.")
                replicas = self.storage.write_replicas(user, file_name, b"")
                now = now_iso()
                meta["files"][ident] = {
                    "identifier": ident,
                    "file_name": file_name,
                    "owner": user,
                    "permission": level,
                    "size": 0,
                    "checksum": compute_checksum(b""),
                    "created_at": now,
                    "modified_at": now,
                    "replicas": replicas,
                }

            self.storage.update_metadata(mutate)
        except FSError as exc:
            log_operation(user, "CREATE_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(user, "CREATE_FILE", ident, "SUCCESS", f"permission={level}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        ident = file_name
        try:
            ident, record = self._resolve(user, file_name, OP_READ)
            lock = FileLock(f"file_{ident}", self.timeout)
            if not lock.acquire(shared=True, wait=0):
                raise FSError(BUSY_MESSAGE)
            try:
                data = self._load_verified(record)
            finally:
                lock.release()
        except FSError as exc:
            log_operation(user, "READ_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(user, "READ_FILE", ident, "SUCCESS", f"size={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        data = content.encode("utf-8")
        ident = file_name
        try:
            if len(data) > self.system_config["max_file_size"]:
                raise FSError("File content exceeds the 500KB limit.")
            ident, _record = self._resolve(user, file_name, OP_WRITE)

            def action():
                def mutate(meta):
                    current = meta["files"].get(ident)
                    if current is None:
                        raise FSError("File not found.")
                    replicas = self.storage.write_replicas(
                        current["owner"], current["file_name"], data)
                    current.update({
                        "size": len(data),
                        "checksum": compute_checksum(data),
                        "modified_at": now_iso(),
                        "replicas": replicas,
                    })

                self.storage.update_metadata(mutate)

            self._run_exclusive(ident, session["client_id"], "WRITE_FILE", action)
        except FSError as exc:
            log_operation(user, "WRITE_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(user, "WRITE_FILE", ident, "SUCCESS", f"size={len(data)}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        ident = file_name
        try:
            ident, _record = self._resolve(user, file_name, OP_DELETE)

            def action():
                def mutate(meta):
                    current = meta["files"].pop(ident, None)
                    if current is None:
                        raise FSError("File not found.")
                    self.storage.remove_replicas(current["owner"], current["file_name"])

                self.storage.update_metadata(mutate)

            self._run_exclusive(ident, session["client_id"], "DELETE_FILE", action)
        except FSError as exc:
            log_operation(user, "DELETE_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(user, "DELETE_FILE", ident, "SUCCESS")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        key = keyword.lower()
        results = []
        for ident, rec in sorted(self.storage.get_metadata()["files"].items()):
            if key not in rec["file_name"].lower():
                continue
            if not is_allowed(OP_READ, user, rec["owner"], rec["permission"]):
                continue
            locations = [
                sid for sid in self.storage.server_ids
                if self.storage.replica_exists(sid, rec["owner"], rec["file_name"])
            ]
            results.append({
                "identifier": ident,
                "file_name": rec["file_name"],
                "owner": rec["owner"],
                "permission": rec["permission"],
                "locations": locations,
            })
        log_operation(user, "SEARCH", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        user = session["username"]
        target = owner or user
        results = []
        for ident, rec in sorted(self.storage.get_metadata()["files"].items()):
            if rec["owner"] != target:
                continue
            if not is_allowed(OP_READ, user, rec["owner"], rec["permission"]):
                continue
            states = self.storage.replica_states(rec["owner"], rec["file_name"], rec["checksum"])
            results.append({
                "identifier": ident,
                "file_name": rec["file_name"],
                "owner": rec["owner"],
                "permission": rec["permission"],
                "size": rec.get("size", 0),
                "distribution": states,
            })
        log_operation(user, "LIST_FILES", target, "SUCCESS", f"count={len(results)}")
        return results

    def integrity_check(self, session_id):
        session = self._require_session(session_id)
        user = session["username"]
        report = []
        for ident, rec in sorted(self.storage.get_metadata()["files"].items()):
            owner = rec["owner"]
            name = rec["file_name"]
            expected = rec["checksum"]
            lock = FileLock(f"file_{ident}", self.timeout)
            if not lock.acquire(shared=True, wait=self.timeout):
                report.append({"identifier": ident, "states": {},
                               "result": "skipped: file is being written"})
                continue
            try:
                states = self.storage.replica_states(owner, name, expected)
                if all(state == STATE_OK for state in states.values()):
                    result = "consistent"
                else:
                    data = self.storage.read_valid(owner, name, expected)
                    if data is None:
                        result = "unrecoverable"
                    else:
                        repaired = self.storage.repair_replicas(owner, name, expected, data)
                        states = self.storage.replica_states(owner, name, expected)
                        if repaired:
                            log_operation("system", "RECOVER", ident, "SUCCESS",
                                          f"repaired={','.join(repaired)}")
                        if all(state == STATE_OK for state in states.values()):
                            result = "repaired"
                        else:
                            result = "partially repaired"
            finally:
                lock.release()
            report.append({"identifier": ident, "states": states, "result": result})
        log_operation(user, "INTEGRITY_CHECK", None, "SUCCESS", f"files={len(report)}")
        return report

    # ----- system operations ------------------------------------------------
    def status(self):
        files = self.storage.get_metadata()["files"]
        distribution = {sid: 0 for sid in self.storage.server_ids}
        for rec in files.values():
            for sid in self.storage.server_ids:
                if self.storage.replica_exists(sid, rec["owner"], rec["file_name"]):
                    distribution[sid] += 1
        return {
            "active_sessions": len(self.sessions.active_sessions()),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.health(),
            "distribution": distribution,
            "file_count": len(files),
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.system_config["storage_servers"]),
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def init_system(self):
        ensure_directories(self.system_config["storage_servers"])
        log_operation("system", "INIT", None, "SUCCESS")
        return "System initialized."

    def cleanup_system(self):
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                path = os.path.join(base, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_directories(self.system_config["storage_servers"])
        log_operation("system", "CLEANUP", None, "SUCCESS")
        return "System cleaned up."
