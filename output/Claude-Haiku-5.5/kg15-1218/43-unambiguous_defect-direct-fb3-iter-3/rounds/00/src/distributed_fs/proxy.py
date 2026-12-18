"""Proxy server: coordinates sessions, permissions, locking, caching metadata and storage."""

import os
import shutil
import threading
import time
import uuid

from distributed_fs import storage
from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    MAX_FILE_BYTES,
    METADATA_FILE,
    PERMISSION_LEVELS,
    SERVER_NAMES,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_default_config,
    ensure_directories,
    load_json,
    load_system_config,
    load_users,
    save_json,
)
from distributed_fs.errors import DFSError
from distributed_fs.locks import ResourceLock
from distributed_fs.logger import log_operation
from distributed_fs.permissions import (
    VALID_OPERATIONS,
    get_permission,
    is_allowed,
    load_permissions,
    remove_permission,
    set_permission,
    verify_permission,
)
from distributed_fs.session import SessionStore

INDEX_RESOURCE = "metadata_index"
BUSY_MESSAGE = "File is being written by another process, please retry later."


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for entry in os.listdir(path):
        full = os.path.join(path, entry)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError as exc:
            raise DFSError(f"Cleanup failed for {full}: {exc}", 500) from exc


class Proxy:
    """Single entry point used by clients for all file operations."""

    def __init__(self):
        ensure_default_config()
        self.system_config = load_system_config()
        self.servers = list(SERVER_NAMES)
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.sessions = SessionStore(int(self.system_config.get("max_clients", 3)), self.timeout)
        self._mutex = threading.RLock()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _load_index():
        data = load_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def _update_index(self, mutate):
        with ResourceLock(
            INDEX_RESOURCE,
            "proxy",
            self.timeout,
            wait=5.0,
            busy_message="Metadata index is busy, please retry later.",
        ):
            index = self._load_index()
            result = mutate(index)
            save_json(METADATA_FILE, index)
        return result

    @staticmethod
    def _validate_name(name):
        if (
            not name
            or len(name) > 128
            or name in (".", "..")
            or name.startswith(".")
            or any(ch in name for ch in '/\\:*?"<>|')
            or any(ord(ch) < 32 for ch in name)
        ):
            raise DFSError("Invalid file name.", 400)

    @staticmethod
    def _resolve(username, file_name, index):
        own_id = f"{username}_{file_name}"
        if own_id in index:
            return own_id
        matches = sorted(fid for fid, meta in index.items() if meta.get("file_name") == file_name)
        if matches:
            return matches[0]
        raise DFSError(f"File not found: {file_name}", 404)

    def _locate(self, username, file_name, operation):
        """Resolve a file for the user and verify the permission. Returns (file_id, meta, level)."""
        index = self._load_index()
        file_id = self._resolve(username, file_name, index)
        meta = index[file_id]
        level = get_permission(file_id)
        verify_permission(username, meta["owner"], file_name, level, operation)
        return file_id, meta, level

    def _enqueue(self, session, operation, target):
        os.makedirs(TEMP_DIR, exist_ok=True)
        stamp = time.time()
        name = f"queue_{int(stamp * 1000)}_{session['client_id']}_{uuid.uuid4().hex[:8]}.json"
        path = os.path.join(TEMP_DIR, name)
        save_json(
            path,
            {
                "client_id": session["client_id"],
                "request_timestamp": stamp,
                "operation": operation,
                "user": session["username"],
                "target": target,
                "status": "pending",
            },
        )
        return path

    @staticmethod
    def _finish(path, code, message):
        data = load_json(path, {})
        if not isinstance(data, dict):
            data = {}
        data["status"] = "completed"
        data["completed_at"] = time.time()
        data["response"] = {"status_code": code, "message": message, "data": None}
        save_json(path, data)

    def _run(self, session_id, operation, target, action):
        """Execute an operation through the operation queue with logging."""
        session = self.sessions.get(session_id)
        user = session["username"]
        queue_path = self._enqueue(session, operation, target)
        try:
            with self._mutex:
                result = action(user)
        except DFSError as exc:
            self._finish(queue_path, exc.code, str(exc))
            log_operation(user, operation, target, "FAILED", str(exc))
            raise
        except OSError as exc:
            message = f"Storage error: {exc}"
            self._finish(queue_path, 500, message)
            log_operation(user, operation, target, "FAILED", message)
            raise DFSError(message, 500) from exc
        self._finish(queue_path, 200, "OK")
        log_operation(user, operation, target, "SUCCESS", "")
        return result

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password):
        users = load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise DFSError("Invalid username or password.", 401)
        try:
            session_id, client_id = self.sessions.login(username)
        except DFSError as exc:
            log_operation(username, "LOGIN_REJECTED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", client_id, "SUCCESS", f"session={session_id}")
        return session_id

    def session_info(self, session_id):
        return self.sessions.get(session_id)

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", session["client_id"], "SUCCESS", "")

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise DFSError(
                f"Invalid permission '{permission}'. Choose one of: {', '.join(PERMISSION_LEVELS)}.",
                400,
            )

        def action(user):
            file_id = f"{user}_{file_name}"
            with ResourceLock(f"file_{file_id}", user, self.timeout, busy_message=BUSY_MESSAGE):
                if file_id in self._load_index():
                    raise DFSError("File already exists.", 409)
                now = time.time()
                meta = {
                    "file_id": file_id,
                    "file_name": file_name,
                    "owner": user,
                    "size": 0,
                    "checksum": storage.sha256_hex(b""),
                    "created": now,
                    "modified": now,
                    "replicas": list(SERVER_NAMES),
                }

                def mutate(index):
                    if file_id in index:
                        raise DFSError("File already exists.", 409)
                    index[file_id] = meta

                for server in SERVER_NAMES:
                    storage.write_atomic(storage.replica_path(server, user, file_id), b"")
                self._update_index(mutate)
                set_permission(file_id, permission)
            return file_id

        return self._run(session_id, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        self._validate_name(file_name)

        def action(user):
            _file_id, meta, _level = self._locate(user, file_name, "read")
            data, _states, _recovered = storage.ensure_replicas(meta)
            return data.decode("utf-8", errors="replace")

        return self._run(session_id, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        self._validate_name(file_name)
        if not isinstance(content, str):
            raise DFSError("Content must be text.", 400)
        payload = content.encode("utf-8")
        if len(payload) > MAX_FILE_BYTES:
            raise DFSError("File exceeds the 500KB size limit.", 400)

        def action(user):
            file_id, meta, _level = self._locate(user, file_name, "write")
            with ResourceLock(f"file_{file_id}", user, self.timeout, busy_message=BUSY_MESSAGE):
                for server in meta["replicas"]:
                    storage.write_atomic(storage.replica_path(server, meta["owner"], file_id), payload)
                digest = storage.sha256_hex(payload)

                def mutate(index):
                    entry = index.get(file_id)
                    if entry is None:
                        raise DFSError("File not found.", 404)
                    entry.update(size=len(payload), checksum=digest, modified=time.time())
                    return dict(entry)

                return self._update_index(mutate)

        return self._run(session_id, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        self._validate_name(file_name)

        def action(user):
            file_id, meta, _level = self._locate(user, file_name, "delete")
            with ResourceLock(f"file_{file_id}", user, self.timeout, busy_message=BUSY_MESSAGE):
                for server in meta["replicas"]:
                    storage.remove_replica(server, meta["owner"], file_id)
                self._update_index(lambda index: index.pop(file_id, None))
                remove_permission(file_id)
            return file_id

        return self._run(session_id, "DELETE_FILE", file_name, action)

    def verify_access(self, session_id, file_name, operation="read"):
        """Check access to a file and return its metadata plus permission level."""
        session = self.sessions.get(session_id)
        self._validate_name(file_name)
        if operation not in VALID_OPERATIONS:
            raise DFSError("Unsupported operation.", 400)
        with self._mutex:
            _file_id, meta, level = self._locate(session["username"], file_name, operation)
        result = dict(meta)
        result["permission"] = level
        return result

    def search_files(self, session_id, keyword):
        def action(user):
            index = self._load_index()
            permissions = load_permissions()
            needle = keyword.lower()
            results = []
            for file_id in sorted(index):
                meta = index[file_id]
                if needle not in meta["file_name"].lower():
                    continue
                level = permissions.get(file_id, "private")
                if not is_allowed(user, meta["owner"], level, "read"):
                    continue
                locations = [
                    s for s in meta["replicas"]
                    if storage.replica_present(s, meta["owner"], file_id)
                ]
                results.append(
                    {
                        "file_id": file_id,
                        "file_name": meta["file_name"],
                        "owner": meta["owner"],
                        "size": meta.get("size", 0),
                        "permission": level,
                        "locations": locations,
                    }
                )
            return results

        return self._run(session_id, "SEARCH_FILE", keyword, action)

    def list_files(self, session_id, owner_name=None):
        def action(user):
            target = owner_name or user
            index = self._load_index()
            permissions = load_permissions()
            results = []
            for file_id in sorted(index):
                meta = index[file_id]
                if meta["owner"] != target:
                    continue
                level = permissions.get(file_id, "private")
                if target != user and not is_allowed(user, target, level, "read"):
                    continue
                results.append(
                    {
                        "file_id": file_id,
                        "file_name": meta["file_name"],
                        "owner": meta["owner"],
                        "size": meta.get("size", 0),
                        "permission": level,
                        "replicas": {
                            s: ("present" if storage.replica_present(s, meta["owner"], file_id) else "missing")
                            for s in meta["replicas"]
                        },
                    }
                )
            return results

        return self._run(session_id, "LIST_FILES", owner_name or "-", action)

    # ------------------------------------------------------------------
    # System operations
    # ------------------------------------------------------------------
    def integrity_check(self, file_name=None, username=None):
        index = self._load_index()
        if file_name is None:
            targets = sorted(index)
        else:
            targets = [self._resolve(username or "", file_name, index)]

        results = []
        for file_id in targets:
            meta = index[file_id]
            states = storage.inspect_replicas(meta)
            consistent = all(state == storage.REPLICA_OK for state in states.values())
            recovered = []
            status = "consistent"
            if not consistent:
                try:
                    _data, _before, recovered = storage.ensure_replicas(meta)
                    states = storage.inspect_replicas(meta)
                    all_ok = all(state == storage.REPLICA_OK for state in states.values())
                    status = "repaired" if all_ok else "degraded"
                except DFSError:
                    status = "unrecoverable"
            results.append(
                {
                    "file_id": file_id,
                    "file_name": meta["file_name"],
                    "owner": meta["owner"],
                    "replicas": states,
                    "consistent": consistent,
                    "recovered": recovered,
                    "status": status,
                }
            )
        log_operation("system", "INTEGRITY_CHECK", file_name or "*", "SUCCESS", f"files={len(results)}")
        return results

    def system_status(self):
        index = self._load_index()
        servers = []
        for name in self.servers:
            count = sum(
                1 for fid, meta in index.items()
                if storage.replica_present(name, meta["owner"], fid)
            )
            servers.append(
                {
                    "name": name,
                    "status": "online" if storage.server_online(name) else "offline",
                    "files": count,
                }
            )
        distribution = []
        for fid in sorted(index):
            meta = index[fid]
            distribution.append(
                {
                    "file_id": fid,
                    "file_name": meta["file_name"],
                    "owner": meta["owner"],
                    "replicas": {
                        s: ("present" if storage.replica_present(s, meta["owner"], fid) else "missing")
                        for s in meta["replicas"]
                    },
                }
            )
        return {
            "active_clients": self.sessions.list_active(),
            "storage_servers": servers,
            "file_distribution": distribution,
        }

    def init_system(self):
        ensure_default_config()
        log_operation("system", "INIT", "-", "SUCCESS", "system directories created")

    def cleanup_system(self):
        with self._mutex:
            try:
                for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
                    _clear_directory(directory)
                self.sessions.clear_all()
            finally:
                ensure_directories()
        log_operation("system", "CLEANUP", "all", "SUCCESS", "user data removed; config preserved")
