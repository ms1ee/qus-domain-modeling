"""Proxy server: authentication, permission checks, routing to storage servers."""
import os
import re

from distributed_fs.auth import CREDENTIAL_OK, UNKNOWN_USER, SessionStore, UserStore
from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    ensure_layout,
    load_system_config,
)
from distributed_fs.errors import FSError
from distributed_fs.fsutil import now_iso, remove_tree_contents, sha256_hex
from distributed_fs.lock import ResourceLock
from distributed_fs.logger import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.permission import is_allowed, validate_level, verify_access
from distributed_fs.storage import StorageCluster

FILE_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
OWNER_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")


def validate_file_name(file_name):
    if (
        not isinstance(file_name, str)
        or not FILE_NAME_PATTERN.fullmatch(file_name)
        or ".." in file_name
        or file_name.endswith((".meta", ".tmp"))
    ):
        raise FSError(
            "Invalid file name. Use letters, digits, '.', '_' or '-' "
            "(max 128 characters, starting with a letter or digit)."
        )


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.cluster = StorageCluster.from_names(self.system_config["storage_servers"])
        self.users = UserStore()
        self.sessions = SessionStore()
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ helpers
    def _require_session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in. Please use the login command first.")
        return session

    def _resolve_owner(self, username, file_name):
        candidates = [username] + [o for o in self.cluster.owners() if o != username]
        for owner in candidates:
            if self.cluster.exists(owner, f"{owner}_{file_name}"):
                return owner
        return None

    def _find_file(self, username, file_name):
        validate_file_name(file_name)
        owner = self._resolve_owner(username, file_name)
        if owner is None:
            raise FSError("File not found.")
        ident = f"{owner}_{file_name}"
        meta = self.cluster.read_meta(owner, ident)
        if meta is None:
            meta = self.cluster.repair(owner, ident, apply=False)["meta"]
        if meta is None:
            raise FSError("File data unavailable on all replicas.")
        return owner, ident, meta

    def _lock(self, ident, owner, wait=1.0):
        return ResourceLock(f"file_{ident}", owner, timeout=self.timeout, wait=wait)

    @staticmethod
    def _new_meta(owner, file_name, permission, data, version):
        now = now_iso()
        return {
            "owner": owner,
            "file_name": file_name,
            "identifier": f"{owner}_{file_name}",
            "permission": permission,
            "created": now,
            "modified": now,
            "size": len(data),
            "checksum": sha256_hex(data),
            "version": version,
        }

    @staticmethod
    def _log_recovery(user, ident, recovered):
        for sid in recovered:
            log_operation(user, "RECOVERY", ident, f"RECOVERED:{sid}")

    def _locations(self, owner, ident):
        return [sid for sid, st in self.cluster.replica_status(owner, ident).items() if st == "OK"]

    # ------------------------------------------------------------ user sessions
    def login(self, client_id, username, password):
        status = self.users.check_credentials(username, password)
        if status == UNKNOWN_USER:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED: unknown user")
            raise FSError("Login failed: user does not exist.")
        if status != CREDENTIAL_OK:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED: wrong password")
            raise FSError("Login failed: incorrect password.")
        try:
            session_id = self.sessions.login(
                client_id, os.getpid(), username, int(self.system_config["max_clients"])
            )
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", f"FAILED: {exc}")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.logout(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user, client_id = session["username"], session["client_id"]
        validate_file_name(file_name)
        if not validate_level(permission):
            raise FSError("Invalid permission level. Choose from: full, writable, readonly, private.")
        ident = f"{user}_{file_name}"
        lock = self._lock(ident, client_id)
        if not lock.acquire():
            raise FSError("File is being written by another process, please retry later.")
        path = self.queue.enqueue(client_id, "CREATE_FILE", ident)
        try:
            if self.cluster.exists(user, ident):
                raise FSError("File already exists.")
            meta = self._new_meta(user, file_name, permission, b"", 1)
            self.cluster.write(user, ident, b"", meta)
            self.queue.complete(path, "DONE")
            log_operation(user, "CREATE_FILE", ident, "SUCCESS", permission=permission,
                          verification="-")
        except FSError as exc:
            self.queue.complete(path, "FAILED", str(exc))
            log_operation(user, "CREATE_FILE", ident, f"FAILED: {exc}", permission=permission)
            raise
        finally:
            lock.release()

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        owner, ident, meta = self._find_file(user, file_name)
        level = meta.get("permission")
        if not verify_access(user, owner, level, "read", ident):
            log_operation(user, "READ_FILE", ident, "FAILED: Permission denied.",
                          permission=level, verification="FAIL")
            raise FSError("Permission denied.")

        report = self.cluster.repair(owner, ident, apply=False)
        if report["recovered"]:
            lock = self._lock(ident, session["client_id"])
            if lock.acquire():
                try:
                    report = self.cluster.repair(owner, ident, apply=True)
                finally:
                    lock.release()
                self._log_recovery(user, ident, report["recovered"])

        if report["content"] is None:
            log_operation(user, "READ_FILE", ident, "FAILED: no replica", permission=level)
            raise FSError("File data unavailable on all replicas.")
        log_operation(user, "READ_FILE", ident, "SUCCESS", permission=level, verification="PASS")
        return report["content"].decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user, client_id = session["username"], session["client_id"]
        owner, ident, meta = self._find_file(user, file_name)
        level = meta.get("permission")
        if not verify_access(user, owner, level, "write", ident):
            log_operation(user, "WRITE_FILE", ident, "FAILED: Permission denied.",
                          permission=level, verification="FAIL")
            raise FSError("Permission denied.")

        data = content.encode("utf-8")
        if len(data) > int(self.system_config["max_file_size"]):
            raise FSError("File exceeds the 500KB size limit.")

        lock = self._lock(ident, client_id)
        if not lock.acquire():
            log_operation(user, "WRITE_FILE", ident, "FAILED: file busy", permission=level)
            raise FSError("File is being written by another process, please retry later.")
        path = self.queue.enqueue(client_id, "WRITE_FILE", ident)
        try:
            report = self.cluster.repair(owner, ident, apply=True)
            self._log_recovery(user, ident, report["recovered"])
            base = report["meta"]
            if base is None:
                raise FSError("File data unavailable on all replicas.")
            new_meta = dict(base)
            new_meta.update({
                "size": len(data),
                "checksum": sha256_hex(data),
                "modified": now_iso(),
                "version": int(base.get("version", 0)) + 1,
            })
            self.cluster.write(owner, ident, data, new_meta)
            self.queue.complete(path, "DONE")
            log_operation(user, "WRITE_FILE", ident, "SUCCESS", permission=level,
                          verification="PASS")
        except FSError as exc:
            self.queue.complete(path, "FAILED", str(exc))
            log_operation(user, "WRITE_FILE", ident, f"FAILED: {exc}", permission=level)
            raise
        finally:
            lock.release()

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user, client_id = session["username"], session["client_id"]
        owner, ident, meta = self._find_file(user, file_name)
        level = meta.get("permission")
        if not verify_access(user, owner, level, "delete", ident):
            log_operation(user, "DELETE_FILE", ident, "FAILED: Permission denied.",
                          permission=level, verification="FAIL")
            raise FSError("Permission denied.")

        lock = self._lock(ident, client_id)
        if not lock.acquire():
            raise FSError("File is being written by another process, please retry later.")
        path = self.queue.enqueue(client_id, "DELETE_FILE", ident)
        try:
            self.cluster.remove(owner, ident)
            self.queue.complete(path, "DONE")
            log_operation(user, "DELETE_FILE", ident, "SUCCESS", permission=level,
                          verification="PASS")
        except FSError as exc:
            self.queue.complete(path, "FAILED", str(exc))
            log_operation(user, "DELETE_FILE", ident, f"FAILED: {exc}", permission=level)
            raise
        finally:
            lock.release()

    def search(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        kw = keyword.lower()
        results = []
        for owner, ident in self.cluster.list_all():
            meta = self.cluster.read_meta(owner, ident)
            if meta is None:
                continue
            name = meta.get("file_name", ident)
            if kw not in name.lower():
                continue
            level = meta.get("permission")
            if not is_allowed(user, owner, level, "read"):
                continue
            results.append({
                "owner": owner,
                "file_name": name,
                "identifier": ident,
                "permission": level,
                "locations": self._locations(owner, ident),
            })
        log_operation(user, "SEARCH", keyword, "SUCCESS")
        return results

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        user = session["username"]
        target = owner or user
        if not OWNER_PATTERN.fullmatch(target):
            raise FSError("Invalid user name.")
        results = []
        for ident in self.cluster.identifiers(target):
            meta = self.cluster.read_meta(target, ident)
            if meta is None:
                continue
            level = meta.get("permission")
            if not is_allowed(user, target, level, "read"):
                continue
            results.append({
                "identifier": ident,
                "owner": target,
                "file_name": meta.get("file_name", ident),
                "permission": level,
                "size": meta.get("size", 0),
                "distribution": self.cluster.replica_status(target, ident),
            })
        log_operation(user, "LIST_FILES", target, "SUCCESS")
        return results

    def integrity(self):
        results = []
        for owner, ident in self.cluster.list_all():
            lock = self._lock(ident, "integrity", wait=2.0)
            if lock.acquire():
                try:
                    report = self.cluster.repair(owner, ident, apply=True)
                finally:
                    lock.release()
            else:
                report = self.cluster.repair(owner, ident, apply=False)
            self._log_recovery("system", ident, report["recovered"])
            log_operation("system", "INTEGRITY_CHECK", ident, report["consistency"])
            results.append({
                "identifier": ident,
                "owner": owner,
                "replicas": report["replicas"],
                "consistency": report["consistency"],
            })
        return results

    # --------------------------------------------------------- system ops
    def status(self):
        active = [
            {"client_id": e.get("client_id"), "username": e.get("username"), "pid": e.get("pid")}
            for e in self.sessions.active_sessions()
        ]
        servers = []
        distribution = {}
        for srv in self.cluster.servers:
            servers.append({"name": srv.server_id, "healthy": srv.is_healthy(), "path": srv.root})
            distribution[srv.server_id] = self.cluster.count_replicas(srv)
        return {
            "active_clients": active,
            "max_clients": int(self.system_config["max_clients"]),
            "servers": servers,
            "distribution": distribution,
            "total_files": len(self.cluster.list_all()),
        }

    def config_info(self):
        return {
            "storage_server_count": int(self.system_config["storage_server_count"]),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_capacity_limit": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.system_config["operation_timeout"]),
        }

    def init_system(self):
        ensure_layout()
        log_operation("system", "INIT_SYSTEM", "-", "SUCCESS")
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            remove_tree_contents(directory)
        ensure_layout()
        return "System cleaned up."
