"""Proxy server: authenticates sessions, enforces permissions, coordinates storage."""

import os
import re
import time

from distributed_fs.config import (
    BUSY_MESSAGE,
    CLIENTS_DIR,
    LOGS_DIR,
    MAX_FILE_SIZE,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    TEMP_DIR,
    clear_directory,
    ensure_layout,
    load_json,
    load_system_config,
    load_users,
    save_json,
)
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.permissions import PermissionManager
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster, make_identifier, sha256_bytes

NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
NOT_LOGGED_IN = "Not logged in. Use: login <username> <password>"


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.operation_timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", MAX_FILE_SIZE))
        self.storage = StorageCluster(self.system_config["storage_servers"], self.operation_timeout)
        self.sessions = SessionManager(self.system_config.get("max_clients", 3), self.operation_timeout)
        self.permissions = PermissionManager(self.operation_timeout)

    # ----- helpers -----
    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.fullmatch(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")

    def _require_session(self, session_id):
        info = self.sessions.get(session_id) if session_id else None
        if info is None:
            raise FSError(NOT_LOGGED_IN)
        return info

    def _locate(self, user, file_name):
        """Resolve a file name to (owner, identifier, meta).

        The current user's own file takes precedence; otherwise another user's
        file with the same name is used.
        """
        ident = make_identifier(user, file_name)
        meta = self.storage.get_meta(ident)
        if meta is not None:
            return user, ident, meta
        for other_ident, other_meta in self.storage.all_meta():
            if other_meta.get("file_name") == file_name:
                return other_meta.get("owner"), other_ident, other_meta
        raise FSError("File not found.")

    def _check(self, user, operation, owner, ident):
        mode = self.permissions.get_mode(ident)
        allowed = PermissionManager.is_allowed(user, owner, mode, operation)
        log_operation(user, "PERMISSION_CHECK", ident, "GRANTED" if allowed else "DENIED",
                      f"operation={operation} permission={mode}")
        if not allowed:
            raise FSError("Permission denied.")

    def _file_lock(self, ident):
        return FileLock(f"file_{ident}", timeout=self.operation_timeout, wait=1.0,
                        busy_message=BUSY_MESSAGE)

    def _begin_op(self, info, operation, target):
        """Record a queued operation in temp/ (kept after completion)."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        client = re.sub(r"[^A-Za-z0-9_]", "_", str(info.get("client_id", "client")))
        path = os.path.join(TEMP_DIR, f"queue_{time.time_ns()}_{client}.json")
        save_json(path, {
            "client_id": info.get("client_id"),
            "user": info.get("username"),
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "status": "running",
        })
        return path

    @staticmethod
    def _end_op(path, status):
        record = load_json(path, {})
        if isinstance(record, dict) and record:
            record["status"] = status
            record["finished"] = time.time()
            save_json(path, record)

    # ----- session -----
    def login(self, username, password, client_id="client"):
        users = load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", f"client={client_id}")
            raise FSError("Invalid username or password.")
        session_id = self.sessions.register(username, client_id)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                      f"client={client_id} session={session_id[:8]}")
        return session_id

    def logout(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            return
        self.sessions.remove(session_id)
        log_operation(info.get("username"), "LOGOUT", "-", "SUCCESS", f"client={info.get('client_id')}")

    # ----- file operations -----
    def create_file(self, session_id, file_name, permission="private"):
        info = self._require_session(session_id)
        user = info["username"]
        self._validate_name(file_name)
        permission = (permission or "private").lower()
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Choose from: full, writable, readonly, private.")
        ident = make_identifier(user, file_name)
        with self._file_lock(ident):
            if self.storage.get_meta(ident) is not None:
                raise FSError("File already exists.")
            op = self._begin_op(info, "CREATE_FILE", ident)
            try:
                replicas = self.storage.write_replicas(user, file_name, b"")
                self.storage.put_meta(ident, {
                    "owner": user,
                    "file_name": file_name,
                    "size": 0,
                    "sha256": sha256_bytes(b""),
                    "created": _now(),
                    "updated": _now(),
                    "replicas": replicas,
                })
                self.permissions.set_mode(ident, permission)
            except Exception:
                self._end_op(op, "failed")
                raise
            self._end_op(op, "done")
        log_operation(user, "CREATE_FILE", ident, "SUCCESS",
                      f"permission={permission} replicas={','.join(replicas)}")

    def read_file(self, session_id, file_name):
        info = self._require_session(session_id)
        user = info["username"]
        self._validate_name(file_name)
        owner, ident, meta = self._locate(user, file_name)
        self._check(user, "read", owner, ident)
        data, recovered = self.storage.read_replicas(owner, file_name, meta.get("sha256"))
        if recovered:
            meta["replicas"] = self.storage.healthy_replicas(owner, file_name, meta.get("sha256"))
            self.storage.put_meta(ident, meta)
            log_operation(user, "RECOVER_REPLICA", ident, "RECOVERED",
                          f"servers={','.join(recovered)}")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise FSError("File content is not valid text.")
        log_operation(user, "READ_FILE", ident, "SUCCESS", f"owner={owner} source=storage")
        return text

    def write_file(self, session_id, file_name, content):
        info = self._require_session(session_id)
        user = info["username"]
        self._validate_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError(f"File too large. Maximum size is {self.max_file_size // 1024}KB.")
        owner, ident, _ = self._locate(user, file_name)
        self._check(user, "write", owner, ident)
        with self._file_lock(ident):
            meta = self.storage.get_meta(ident)
            if meta is None:
                raise FSError("File not found.")
            op = self._begin_op(info, "WRITE_FILE", ident)
            try:
                replicas = self.storage.write_replicas(owner, file_name, data)
                meta.update({
                    "size": len(data),
                    "sha256": sha256_bytes(data),
                    "replicas": replicas,
                    "updated": _now(),
                })
                self.storage.put_meta(ident, meta)
            except Exception:
                self._end_op(op, "failed")
                raise
            self._end_op(op, "done")
        log_operation(user, "WRITE_FILE", ident, "SUCCESS",
                      f"owner={owner} size={len(data)} replicas={','.join(replicas)}")

    def delete_file(self, session_id, file_name):
        info = self._require_session(session_id)
        user = info["username"]
        self._validate_name(file_name)
        owner, ident, _ = self._locate(user, file_name)
        self._check(user, "delete", owner, ident)
        with self._file_lock(ident):
            op = self._begin_op(info, "DELETE_FILE", ident)
            try:
                self.storage.delete_replicas(owner, file_name)
                self.storage.remove_meta(ident)
                self.permissions.remove(ident)
            except Exception:
                self._end_op(op, "failed")
                raise
            self._end_op(op, "done")
        log_operation(user, "DELETE_FILE", ident, "SUCCESS", f"owner={owner}")

    def file_details(self, session_id, file_name):
        info = self._require_session(session_id)
        self._validate_name(file_name)
        owner, ident, meta = self._locate(info["username"], file_name)
        return {
            "file_name": meta.get("file_name"),
            "owner": owner,
            "identifier": ident,
            "permission": self.permissions.get_mode(ident),
            "size": meta.get("size", 0),
            "created": meta.get("created", "-"),
            "updated": meta.get("updated", "-"),
            "replicas": list(meta.get("replicas", [])),
        }

    def list_files(self, session_id, username=None):
        if username is None:
            username = self._require_session(session_id)["username"]
        rows = []
        for ident, meta in self.storage.all_meta():
            if meta.get("owner") != username:
                continue
            rows.append({
                "file_name": meta.get("file_name"),
                "owner": meta.get("owner"),
                "identifier": ident,
                "permission": self.permissions.get_mode(ident),
                "size": meta.get("size", 0),
                "replicas": list(meta.get("replicas", [])),
            })
        return rows

    def search_files(self, session_id, keyword):
        info = self._require_session(session_id)
        needle = keyword.lower()
        rows = []
        for ident, meta in self.storage.all_meta():
            name = str(meta.get("file_name", ""))
            if needle in name.lower():
                rows.append({
                    "file_name": name,
                    "owner": meta.get("owner"),
                    "identifier": ident,
                    "permission": self.permissions.get_mode(ident),
                    "size": meta.get("size", 0),
                    "replicas": list(meta.get("replicas", [])),
                })
        log_operation(info["username"], "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(rows)}")
        return rows

    # ----- integrity, status, cleanup -----
    def integrity_check(self):
        results = []
        for ident, meta in self.storage.all_meta():
            owner = meta.get("owner")
            name = meta.get("file_name")
            sha = meta.get("sha256")
            before = self.storage.check_replicas(owner, name, sha)
            repaired = []
            error = None
            if any(v in ("missing", "corrupt") for v in before.values()):
                try:
                    _, repaired = self.storage.read_replicas(owner, name, sha)
                except FSError as exc:
                    error = str(exc)
            after = self.storage.check_replicas(owner, name, sha)
            healthy = [s for s, v in after.items() if v == "ok"]
            if healthy and len(healthy) == len(after):
                status = "consistent"
            elif healthy:
                status = "degraded"
            else:
                status = "lost"
            if sorted(healthy) != sorted(meta.get("replicas", [])):
                meta["replicas"] = healthy
                self.storage.put_meta(ident, meta)
            log_operation("system", "INTEGRITY_CHECK", ident, status.upper(),
                          f"repaired={','.join(repaired) or '-'}")
            results.append({
                "identifier": ident,
                "owner": owner,
                "file_name": name,
                "replicas": after,
                "status": status,
                "repaired": repaired,
                "error": error,
            })
        return results

    def system_status(self):
        metas = self.storage.all_meta()
        servers = {}
        for server in self.storage.server_names:
            servers[server] = {
                "available": self.storage.is_available(server),
                "files": sum(1 for _, m in metas if server in m.get("replicas", [])),
            }
        files = [{
            "identifier": ident,
            "owner": m.get("owner"),
            "file_name": m.get("file_name"),
            "replicas": list(m.get("replicas", [])),
        } for ident, m in metas]
        return {
            "clients": self.sessions.active(),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "files": files,
        }

    def cleanup(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            clear_directory(directory)
        ensure_layout()
        self.permissions.reset()
