"""Proxy server: session handling, permission checks, and file operations."""
import datetime
import os
import shutil

from distributed_fs.concurrency import FileLock, enqueue_operation
from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation
from distributed_fs.metadata import (
    MetadataStore,
    check_access,
    make_identifier,
    normalize_permission,
    validate_file_name,
)
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.session import SessionManager
from distributed_fs.settings import ensure_default_config, load_system_config, verify_credentials
from distributed_fs.storage import StorageCluster, content_checksum


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _clear_dir(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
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
        ensure_default_config()
        self.system_config = load_system_config()
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.metadata = MetadataStore()
        self.sessions = SessionManager(self.system_config["max_clients"])

    # ----- helpers -------------------------------------------------------
    def _timeout(self):
        return int(self.system_config.get("operation_timeout", 60))

    def _require_session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise DFSError("Please login first.")
        return session

    def _resolve(self, username, file_name):
        identifier, record = self.metadata.resolve(username, file_name)
        if record is None:
            raise DFSError("File not found.")
        return identifier, record

    def _check(self, username, operation, identifier, record):
        allowed = check_access(record, username, operation)
        result = f"{operation.upper()}_{'GRANTED' if allowed else 'DENIED'}"
        log_operation(username, "PERMISSION_CHECK", identifier, result, record.get("permission"))
        if not allowed:
            raise DFSError("Permission denied.")

    def initialize(self):
        ensure_base_dirs()
        ensure_default_config()
        self.system_config = load_system_config()
        self.storage = StorageCluster(self.system_config["storage_servers"])
        return "System initialized."

    # ----- session -------------------------------------------------------
    def login(self, client_id, username, password):
        error = verify_credentials(username, password)
        if error:
            log_operation(username or "-", "LOGIN_FAILED", "-", "AUTH_FAILED")
            raise DFSError(error)
        try:
            session_id = self.sessions.login(client_id, username, os.getpid())
        except DFSError:
            log_operation(username, "LOGIN_FAILED", "-", "MAX_CLIENTS_REACHED")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            return
        self.sessions.logout(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ----- file operations ----------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        level = normalize_permission(permission)
        identifier = make_identifier(user, file_name)
        with FileLock(identifier, holder=session["client_id"], timeout=self._timeout()):
            if self.metadata.get(identifier) is not None:
                log_operation(user, "CREATE_FILE", identifier, "ALREADY_EXISTS", level)
                raise DFSError("File already exists.")
            enqueue_operation(identifier, session["client_id"], "CREATE_FILE")
            self.storage.write_all(user, identifier, "")
            self.metadata.put(identifier, {
                "owner": user,
                "file_name": file_name,
                "permission": level,
                "created_at": _now(),
                "size": 0,
                "checksum": content_checksum(""),
            })
        log_operation(user, "CREATE_FILE", identifier, "SUCCESS", level)
        return identifier

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        identifier, record = self._resolve(user, file_name)
        self._check(user, "read", identifier, record)
        content, repaired = self.storage.fetch(record["owner"], identifier, record["checksum"])
        if repaired:
            log_operation(user, "RECOVER_REPLICA", identifier, "RECOVERED:" + ",".join(repaired),
                          record["permission"])
        log_operation(user, "READ_FILE", identifier, "SUCCESS", record["permission"])
        return content

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        size = len(content.encode("utf-8"))
        if size > int(self.system_config.get("max_file_size", 512000)):
            raise DFSError("File exceeds the maximum size of 500KB.")
        identifier, record = self._resolve(user, file_name)
        self._check(user, "write", identifier, record)
        enqueue_operation(identifier, session["client_id"], "WRITE_FILE")
        with FileLock(identifier, holder=session["client_id"], timeout=self._timeout()):
            self.storage.write_all(record["owner"], identifier, content)
            self.metadata.update(identifier, size=size,
                                 checksum=content_checksum(content), updated_at=_now())
        log_operation(user, "WRITE_FILE", identifier, "SUCCESS", record["permission"])

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        identifier, record = self._resolve(user, file_name)
        self._check(user, "delete", identifier, record)
        enqueue_operation(identifier, session["client_id"], "DELETE_FILE")
        with FileLock(identifier, holder=session["client_id"], timeout=self._timeout()):
            self.storage.delete_all(record["owner"], identifier)
            self.metadata.remove(identifier)
        log_operation(user, "DELETE_FILE", identifier, "SUCCESS", record["permission"])

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        owner = owner or session["username"]
        result = []
        for identifier, record in sorted(self.metadata.all().items()):
            if record.get("owner") != owner:
                continue
            result.append({
                "identifier": identifier,
                "file_name": record.get("file_name"),
                "owner": owner,
                "permission": record.get("permission"),
                "size": record.get("size", 0),
                "replicas": self.storage.locations(owner, identifier),
            })
        return result

    def search(self, session_id, keyword):
        self._require_session(session_id)
        keyword = (keyword or "").lower()
        found = {}
        for server in self.storage.servers:
            if not self.storage.is_healthy(server):
                continue
            root = os.path.join(SERVERS_DIR, server)
            try:
                owners = sorted(os.listdir(root))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for name in names:
                    if name.startswith(".tmp_") or not os.path.isfile(os.path.join(owner_dir, name)):
                        continue
                    if keyword in name.lower():
                        found.setdefault(name, []).append(server)
        return [{"identifier": n, "locations": locs} for n, locs in sorted(found.items())]

    # ----- system --------------------------------------------------------
    def status(self):
        sessions = self.sessions.list_sessions()
        distribution = {}
        for identifier, record in sorted(self.metadata.all().items()):
            distribution[identifier] = self.storage.locations(record.get("owner", ""), identifier)
        return {
            "active_sessions": len(sessions),
            "max_clients": int(self.system_config["max_clients"]),
            "servers": self.storage.health_report(),
            "distribution": distribution,
        }

    def config(self):
        return dict(self.system_config)

    def integrity_check(self):
        records = self.metadata.all()
        if not records:
            return ["No files to check."]
        lines = []
        for identifier in sorted(records):
            record = records[identifier]
            owner = record.get("owner", "")
            checksum = record.get("checksum", "")
            repaired = []
            try:
                _, repaired = self.storage.fetch(owner, identifier, checksum)
            except DFSError:
                repaired = []
            status = self.storage.replica_status(owner, identifier, checksum)
            if all(v == "consistent" for v in status.values()):
                overall = "RECOVERED" if repaired else "OK"
            elif any(v == "consistent" for v in status.values()):
                overall = "DEGRADED"
            else:
                overall = "LOST"
            detail = ", ".join(f"{s}={v}" for s, v in status.items())
            lines.append(f"{identifier}: {detail} -> {overall}")
        log_operation("system", "INTEGRITY_CHECK", "-", f"FILES={len(records)}")
        return lines

    def cleanup(self):
        _clear_dir(SERVERS_DIR)
        _clear_dir(CLIENTS_DIR)
        _clear_dir(LOGS_DIR)
        self.metadata.reset()
        ensure_base_dirs()
        log_operation("system", "CLEANUP", "-", "SUCCESS")
        return "System cleaned up."
