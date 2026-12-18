"""Proxy server: coordinates sessions, permissions, locking, queues, metadata and storage."""
import datetime
import os
import re
import shutil
import time

from distributed_fs.config_store import ConfigStore
from distributed_fs.errors import FSError
from distributed_fs.file_index import FileIndex
from distributed_fs.fileutil import sha256_text
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.op_queue import OperationQueue
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.permissions import LEVELS, is_allowed, is_valid_level
from distributed_fs.session import SessionManager
from distributed_fs.storage import OK, StorageCluster

NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
RETRY_ATTEMPTS = 3


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _clear_directory(path):
    if not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                os.remove(full)
        except OSError:
            pass


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        self.config = ConfigStore()
        cfg = self.config.load_system()
        servers = list(cfg.get("storage_servers") or [])
        self.system_config = {
            "cache_size": int(cfg["cache_capacity"]),
            "max_clients": int(cfg["max_clients"]),
            "operation_timeout_seconds": int(cfg["operation_timeout_seconds"]),
            "max_file_size_kb": int(cfg["max_file_size_kb"]),
            "storage_servers": servers,
            "storage_server_count": len(servers),
        }
        self.storage = StorageCluster(servers)
        self.storage.ensure_dirs()
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.index = FileIndex()
        self.queue = OperationQueue(self.system_config["operation_timeout_seconds"])

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Session expired or invalid. Please login again.")
        return session

    @staticmethod
    def _file_id(owner, file_name):
        return f"{owner}_{file_name}"

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")

    def _resolve(self, username, file_name):
        own_id = self._file_id(username, file_name)
        record = self.index.get(own_id)
        if record is not None:
            return own_id, record
        candidates = sorted(
            (
                (fid, rec)
                for fid, rec in self.index.all().items()
                if isinstance(rec, dict)
                and rec.get("file_name") == file_name
                and rec.get("owner") != username
            ),
            key=lambda item: item[0],
        )
        if candidates:
            return candidates[0]
        raise FSError("File not found.")

    def _level_of(self, file_id):
        return self.config.get_permission(file_id) or "private"

    def _check_access(self, username, file_id, record, operation, log=True):
        level = self._level_of(file_id)
        allowed = is_allowed(record.get("owner"), username, level, operation)
        if log:
            log_permission_check(username, operation, file_id, level, allowed)
        if not allowed:
            raise FSError("Permission denied.")

    def _file_lock(self, file_id, owner):
        return FileLock(
            file_id,
            owner=owner,
            timeout=0.0,
            stale_after=self.system_config["operation_timeout_seconds"],
            busy_message="File is being written by another process, please retry later.",
        )

    def _persist(self, owner, file_id, file_name, content, created=None):
        checksum = sha256_text(content)
        self.storage.write_replicas(owner, file_id, content)
        now = _now()
        record = {
            "file_id": file_id,
            "file_name": file_name,
            "owner": owner,
            "created": created or now,
            "modified": now,
            "size": len(content.encode("utf-8")),
            "checksum": checksum,
            "replicas": list(self.storage.server_ids),
        }
        self.index.put(file_id, record)
        return record

    # ------------------------------------------------------------ session ops
    def login(self, username, password, client_id, pid):
        try:
            user_id = self.config.authenticate(username, password)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", exc.message)
            raise
        try:
            session_id = self.sessions.login(user_id, client_id, pid)
        except FSError as exc:
            log_operation(user_id, "LOGIN_FAILED", "-", "FAILURE", exc.message)
            raise
        log_operation(user_id, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id} session={session_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.logout(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS", f"client={session.get('client_id')}")

    def authorize(self, session_id, file_name, operation):
        session = self._session(session_id)
        username = session["username"]
        file_id, record = self._resolve(username, file_name)
        self._check_access(username, file_id, record, operation, log=True)
        return file_id

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        self._validate_name(file_name)
        if not is_valid_level(permission):
            raise FSError("Invalid permission level. Use one of: " + ", ".join(LEVELS) + ".")
        file_id = self._file_id(username, file_name)
        if self.index.get(file_id) is not None:
            raise FSError("File already exists.")
        with self._file_lock(file_id, username):
            if self.index.get(file_id) is not None:
                raise FSError("File already exists.")
            entry = self.queue.enqueue(file_id, session.get("client_id"), "CREATE_FILE")
            try:
                self._persist(username, file_id, file_name, "")
                self.config.set_permission(file_id, permission)
            except FSError as exc:
                log_operation(username, "CREATE_FILE", file_id, "FAILURE", exc.message)
                self.queue.complete(file_id, entry["entry_id"], "failed")
                raise
            self.queue.complete(file_id, entry["entry_id"])
        log_operation(username, "CREATE_FILE", file_id, "SUCCESS", f"permission={permission}")

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        last_error = None
        for _ in range(RETRY_ATTEMPTS):
            file_id, record = self._resolve(username, file_name)
            self._check_access(username, file_id, record, "read", log=False)
            try:
                content, repaired = self.storage.read_content(
                    record.get("owner"), file_id, record.get("checksum"), record.get("replicas", [])
                )
            except FSError as exc:
                last_error = exc
                time.sleep(0.05)
                continue
            for sid in repaired:
                log_operation("system", "RECOVER_REPLICA", file_id, "SUCCESS", f"server={sid}")
            log_operation(username, "READ_FILE", file_id, "SUCCESS", f"size={record.get('size', 0)}")
            return content
        raise last_error

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        self._validate_name(file_name)
        size = len(content.encode("utf-8"))
        max_bytes = int(self.system_config["max_file_size_kb"]) * 1024
        if size > max_bytes:
            raise FSError(f"File exceeds the maximum size of {self.system_config['max_file_size_kb']}KB.")
        file_id, record = self._resolve(username, file_name)
        self._check_access(username, file_id, record, "write", log=True)
        with self._file_lock(file_id, username):
            entry = self.queue.enqueue(file_id, session.get("client_id"), "WRITE_FILE")
            try:
                self._persist(
                    record.get("owner"),
                    file_id,
                    record.get("file_name", file_name),
                    content,
                    created=record.get("created"),
                )
            except FSError as exc:
                log_operation(username, "WRITE_FILE", file_id, "FAILURE", exc.message)
                self.queue.complete(file_id, entry["entry_id"], "failed")
                raise
            self.queue.complete(file_id, entry["entry_id"])
        log_operation(username, "WRITE_FILE", file_id, "SUCCESS", f"size={size}")

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        file_id, record = self._resolve(username, file_name)
        self._check_access(username, file_id, record, "delete", log=True)
        with self._file_lock(file_id, username):
            entry = self.queue.enqueue(file_id, session.get("client_id"), "DELETE_FILE")
            self.storage.delete_replicas(record.get("owner"), file_id, record.get("replicas", []))
            self.index.remove(file_id)
            self.config.remove_permission(file_id)
            self.queue.complete(file_id, entry["entry_id"])
        log_operation(username, "DELETE_FILE", file_id, "SUCCESS")

    def search(self, session_id, keyword):
        session = self._session(session_id)
        username = session["username"]
        needle = keyword.lower()
        results = []
        for fid, rec in sorted(self.index.all().items(), key=lambda item: item[0]):
            if not isinstance(rec, dict):
                continue
            name = rec.get("file_name", "")
            if needle not in name.lower():
                continue
            level = self._level_of(fid)
            if not is_allowed(rec.get("owner"), username, level, "read"):
                continue
            statuses = self.storage.check_replicas(
                rec.get("owner"), fid, rec.get("checksum"), rec.get("replicas", [])
            )
            locations = [sid for sid, st in statuses.items() if st == OK]
            results.append({
                "file_id": fid,
                "file_name": name,
                "owner": rec.get("owner"),
                "permission": level,
                "locations": locations,
            })
        log_operation(username, "SEARCH", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        username = session["username"]
        target = owner or username
        rows = []
        for fid, rec in sorted(self.index.all().items(), key=lambda item: item[0]):
            if not isinstance(rec, dict) or rec.get("owner") != target:
                continue
            level = self._level_of(fid)
            if not is_allowed(target, username, level, "read"):
                continue
            statuses = self.storage.check_replicas(target, fid, rec.get("checksum"), rec.get("replicas", []))
            rows.append({
                "file_id": fid,
                "file_name": rec.get("file_name", ""),
                "owner": target,
                "permission": level,
                "size": rec.get("size", 0),
                "modified": rec.get("modified", ""),
                "replicas": statuses,
            })
        return rows

    # ------------------------------------------------------ system operations
    def integrity_check(self):
        results = []
        for fid, rec in sorted(self.index.all().items(), key=lambda item: item[0]):
            if not isinstance(rec, dict):
                continue
            statuses, repaired, _ = self.storage.verify_and_repair(
                rec.get("owner"), fid, rec.get("checksum"), rec.get("replicas", [])
            )
            healthy = [sid for sid, st in statuses.items() if st == OK]
            if len(healthy) == len(statuses):
                consistency = "CONSISTENT"
            elif healthy:
                consistency = "DEGRADED"
            else:
                consistency = "UNRECOVERABLE"
            for sid in repaired:
                log_operation("system", "RECOVER_REPLICA", fid, "SUCCESS", f"server={sid}")
            results.append({
                "file_id": fid,
                "file_name": rec.get("file_name", ""),
                "owner": rec.get("owner"),
                "replicas": statuses,
                "repaired": repaired,
                "consistency": consistency,
            })
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    def system_status(self):
        sessions = self.sessions.list_online()
        distribution = {sid: 0 for sid in self.storage.server_ids}
        files = 0
        for fid, rec in self.index.all().items():
            if not isinstance(rec, dict):
                continue
            files += 1
            for sid in self.storage.server_ids:
                if self.storage.replica_exists(rec.get("owner"), fid, sid):
                    distribution[sid] += 1
        return {
            "active_sessions": len(sessions),
            "max_clients": self.system_config["max_clients"],
            "sessions": sessions,
            "servers": self.storage.server_status(),
            "files": files,
            "distribution": distribution,
        }

    def init_system(self):
        ensure_base_dirs()
        self.storage.ensure_dirs()
        ConfigStore()
        log_operation("system", "INIT", "-", "SUCCESS")

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_base_dirs()
        self.storage.ensure_dirs()
        log_operation("system", "CLEANUP", "-", "SUCCESS")
