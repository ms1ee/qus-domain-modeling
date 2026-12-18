"""Proxy server: sessions, permission checks, locking, metadata and replication."""
import os
import re
import shutil
import time

from distributed_fs import auth, settings
from distributed_fs.errors import FSError
from distributed_fs.file_lock import FileLock
from distributed_fs.logger import log_event
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster, checksum

BUSY_MESSAGE = "File is being written by another process. Please retry later."
NAME_INVALID = "Invalid file name."
READ_WAIT_SECONDS = 5.0


def _safe_name(text):
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)


def _clear_directory(path):
    """Delete the contents of a directory but keep the directory itself."""
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass


class Proxy:
    def __init__(self):
        settings.ensure_base_dirs()
        self.system_config = settings.load_system_config()
        auth.load_users()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.client_id = f"client_{os.getpid()}"
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.storage.ensure_dirs()
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self._meta_lock_path = os.path.join(settings.TEMP_DIR, "metadata.lock")

    # ------------------------------------------------------------------ helpers
    def _ensure_storage(self):
        self.storage.ensure_dirs()

    def _load_meta(self):
        meta = settings.load_json(settings.METADATA_FILE, {})
        return meta if isinstance(meta, dict) else {}

    def _update_meta(self, func):
        lock = FileLock(self._meta_lock_path, self.timeout)
        if not lock.acquire(wait=self.timeout):
            raise FSError("System is busy. Please retry later.")
        try:
            meta = self._load_meta()
            result = func(meta)
            settings.save_json(settings.METADATA_FILE, meta)
            return result
        finally:
            lock.release()

    def _file_lock(self, identifier):
        return FileLock(os.path.join(settings.TEMP_DIR, f"{_safe_name(identifier)}.lock"),
                        self.timeout)

    def _enqueue(self, operation, identifier, requester):
        """Write an operation queue record to temp/ (records stay after completion)."""
        record = {
            "client_id": self.client_id,
            "user": requester,
            "operation": operation,
            "target": identifier,
            "timestamp": time.time(),
        }
        name = f"queue_{_safe_name(identifier)}_{self.client_id}_{time.time_ns()}.json"
        settings.save_json(os.path.join(settings.TEMP_DIR, name), record)

    def _check(self, requester, identifier, record, action):
        allowed = auth.has_permission(requester, record["owner"], record["permission"], action)
        log_event(requester, "PERMISSION_CHECK", target=identifier,
                  permission=record["permission"],
                  result="GRANTED" if allowed else "DENIED",
                  detail=f"operation={action.upper()}")
        if not allowed:
            raise FSError("Permission denied.")

    @staticmethod
    def _resolve(meta, requester, file_name):
        own = f"{requester}_{file_name}"
        if own in meta and meta[own].get("name") == file_name:
            return own
        matches = sorted(k for k, v in meta.items() if v.get("name") == file_name)
        if not matches:
            raise FSError("File not found.")
        return matches[0]

    @staticmethod
    def _validate_name(name):
        if (not name or name in (".", "..") or len(name) > 255
                or any(c in name for c in "/\\\x00")):
            raise FSError(NAME_INVALID)

    def current_user(self, session_id):
        if not session_id:
            raise FSError("Not logged in.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Not logged in.")
        return session["username"]

    # ------------------------------------------------------- session handling
    def login(self, username, password):
        try:
            auth.authenticate(username, password)
            session_id = self.sessions.register(username, self.client_id)
        except FSError as exc:
            log_event(username, "LOGIN_FAILED", result="FAILED", detail=str(exc))
            raise
        log_event(username, "LOGIN_SUCCESS", result="SUCCESS", detail=f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username = self.current_user(session_id)
        self.sessions.unregister(session_id)
        log_event(username, "LOGOUT", result="SUCCESS")

    # ----------------------------------------------------------- file commands
    def create_file(self, session_id, file_name, permission):
        requester = self.current_user(session_id)
        self._validate_name(file_name)
        level = auth.normalize_permission(permission)
        identifier = f"{requester}_{file_name}"
        self._ensure_storage()
        self._enqueue("CREATE_FILE", identifier, requester)
        lock = self._file_lock(identifier)
        if not lock.acquire(shared=False, wait=0.0):
            raise FSError(BUSY_MESSAGE)
        try:
            def add(meta):
                if identifier in meta:
                    raise FSError("File already exists.")
                now = time.time()
                meta[identifier] = {
                    "name": file_name,
                    "owner": requester,
                    "permission": level,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": checksum(b""),
                    "replicas": [],
                }

            self._update_meta(add)
            try:
                written = self.storage.write_replicas(requester, identifier, b"")
            except FSError:
                self._update_meta(lambda m: m.pop(identifier, None))
                raise
            self._update_meta(lambda m: m[identifier].update(replicas=written))
        finally:
            lock.release()
        log_event(requester, "CREATE_FILE", target=identifier, permission=level,
                  result="SUCCESS")

    def read_file(self, session_id, file_name):
        requester = self.current_user(session_id)
        meta = self._load_meta()
        identifier = self._resolve(meta, requester, file_name)
        record = meta[identifier]
        self._check(requester, identifier, record, "read")
        self._enqueue("READ_FILE", identifier, requester)
        self._ensure_storage()
        lock = self._file_lock(identifier)
        if not lock.acquire(shared=True, wait=READ_WAIT_SECONDS):
            raise FSError(BUSY_MESSAGE)
        try:
            self.storage.repair(record["owner"], identifier, record["checksum"])
            data = self.storage.read_valid(record["owner"], identifier, record["checksum"])
        finally:
            lock.release()
        if data is None:
            log_event(requester, "READ_FILE", target=identifier,
                      permission=record["permission"], result="FAILED",
                      detail="no valid replica")
            raise FSError("No valid replica available.")
        log_event(requester, "READ_FILE", target=identifier,
                  permission=record["permission"], result="SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        requester = self.current_user(session_id)
        meta = self._load_meta()
        identifier = self._resolve(meta, requester, file_name)
        record = meta[identifier]
        self._check(requester, identifier, record, "write")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the maximum size of 500KB.")
        self._enqueue("WRITE_FILE", identifier, requester)
        self._ensure_storage()
        lock = self._file_lock(identifier)
        if not lock.acquire(shared=False, wait=0.0):
            raise FSError(BUSY_MESSAGE)
        try:
            written = self.storage.write_replicas(record["owner"], identifier, data)
            digest = checksum(data)

            def update(m):
                if identifier not in m:
                    raise FSError("File not found.")
                m[identifier].update(size=len(data), checksum=digest,
                                     modified=time.time(), replicas=written)

            self._update_meta(update)
        finally:
            lock.release()
        log_event(requester, "WRITE_FILE", target=identifier,
                  permission=record["permission"], result="SUCCESS",
                  detail=f"size={len(data)} replicas={','.join(written)}")

    def delete_file(self, session_id, file_name):
        requester = self.current_user(session_id)
        meta = self._load_meta()
        identifier = self._resolve(meta, requester, file_name)
        record = meta[identifier]
        self._check(requester, identifier, record, "delete")
        self._enqueue("DELETE_FILE", identifier, requester)
        self._ensure_storage()
        lock = self._file_lock(identifier)
        if not lock.acquire(shared=False, wait=0.0):
            raise FSError(BUSY_MESSAGE)
        try:
            self.storage.delete_replicas(record["owner"], identifier)
            self._update_meta(lambda m: m.pop(identifier, None))
        finally:
            lock.release()
        log_event(requester, "DELETE_FILE", target=identifier,
                  permission=record["permission"], result="SUCCESS")

    def search(self, session_id, keyword):
        requester = self.current_user(session_id)
        meta = self._load_meta()
        needle = keyword.lower()
        results = []
        for identifier in sorted(meta):
            record = meta[identifier]
            if needle not in record.get("name", "").lower():
                continue
            if not auth.has_permission(requester, record["owner"], record["permission"], "read"):
                continue
            results.append({
                "identifier": identifier,
                "name": record["name"],
                "owner": record["owner"],
                "permission": record["permission"],
                "locations": self.storage.distribution(record["owner"], identifier),
            })
        log_event(requester, "SEARCH_FILE", target=keyword, result=f"{len(results)} found")
        return results

    def list_files(self, session_id, target_user=None):
        requester = self.current_user(session_id)
        owner = target_user or requester
        meta = self._load_meta()
        self._ensure_storage()
        results = []
        for identifier in sorted(meta):
            record = meta[identifier]
            if record["owner"] != owner:
                continue
            if not auth.has_permission(requester, owner, record["permission"], "read"):
                continue
            results.append({
                "identifier": identifier,
                "name": record["name"],
                "owner": owner,
                "permission": record["permission"],
                "size": record.get("size", 0),
                "replicas": self.storage.replica_states(owner, identifier, record["checksum"]),
            })
        log_event(requester, "LIST_FILES", target=owner, result=f"{len(results)} files")
        return results

    def integrity_check(self, session_id):
        requester = self.current_user(session_id)
        self._ensure_storage()
        meta = self._load_meta()
        report = []
        for identifier in sorted(meta):
            record = meta[identifier]
            owner, expected = record["owner"], record["checksum"]
            lock = self._file_lock(identifier)
            if not lock.acquire(shared=True, wait=READ_WAIT_SECONDS):
                report.append({"identifier": identifier, "status": "BUSY",
                               "replicas": {}, "recovered": [], "consistency": "unknown"})
                continue
            try:
                states = self.storage.replica_states(owner, identifier, expected)
                recovered = []
                if any(v != "ok" for v in states.values()):
                    recovered = self.storage.repair(owner, identifier, expected)
                    states = self.storage.replica_states(owner, identifier, expected)
            finally:
                lock.release()
            if all(v == "ok" for v in states.values()):
                status = "OK"
            elif any(v == "ok" for v in states.values()):
                status = "DEGRADED"
            else:
                status = "CORRUPTED"
            report.append({
                "identifier": identifier,
                "name": record["name"],
                "owner": owner,
                "status": status,
                "replicas": states,
                "recovered": recovered,
                "consistency": "consistent" if status == "OK" else "inconsistent",
            })
        log_event(requester, "INTEGRITY_CHECK", result=f"{len(report)} files checked")
        return report

    # ------------------------------------------------------------ system level
    def system_status(self):
        self._ensure_storage()
        meta = self._load_meta()
        distribution = {s: 0 for s in self.storage.server_names}
        for identifier, record in meta.items():
            for server in self.storage.distribution(record["owner"], identifier):
                distribution[server] += 1
        return {
            "active_sessions": self.sessions.count_active(),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.server_status(),
            "distribution": distribution,
            "files": len(meta),
        }

    def config_info(self):
        return {
            "storage_servers": len(self.system_config["storage_servers"]),
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def init_system(self):
        settings.ensure_base_dirs()
        auth.load_users()
        settings.load_system_config()
        self._ensure_storage()
        log_event("system", "INIT_SYSTEM", result="SUCCESS")

    def cleanup_system(self):
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
            _clear_directory(directory)
        settings.ensure_base_dirs()
        self._ensure_storage()
        log_event("system", "CLEANUP", result="SUCCESS")
