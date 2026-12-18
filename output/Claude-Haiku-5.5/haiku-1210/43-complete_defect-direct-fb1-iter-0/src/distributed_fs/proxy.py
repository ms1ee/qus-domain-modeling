"""Proxy server: session management, access control, file operations and replica management."""
import hmac
import os
import time
import uuid

from .config import ensure_layout, load_system_config, load_users, read_json, write_json
from .errors import (
    AuthError,
    FileBusyError,
    FileMissingError,
    FSError,
    MaxClientsError,
    PermissionDeniedError,
    ValidationError,
)
from .locking import FileLock, complete_operation, enqueue_operation
from .logger import log_operation
from .paths import INDEX_FILE, SESSIONS_FILE
from .permissions import PERMISSION_LEVELS, allowed, validate_file_name
from .storage import StorageManager


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.storage = StorageManager(self.system_config)
        self.servers = list(self.storage.servers)
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.max_file_bytes = int(self.system_config.get("max_file_size_kb", 500)) * 1024

    # ------------------------------------------------------------------ sessions
    def _load_sessions(self):
        data = read_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_sessions(self, sessions):
        write_json(SESSIONS_FILE, sessions)

    def _sessions_lock(self):
        return FileLock(
            "sessions",
            owner="proxy",
            timeout=self.timeout,
            wait=5.0,
            busy_message="Session store is busy. Please retry later.",
        )

    def _live_sessions(self, sessions):
        return {
            sid: s
            for sid, s in sessions.items()
            if isinstance(s, dict) and s.get("status") == "online" and _pid_alive(s.get("pid"))
        }

    def _session(self, session_id):
        if not session_id:
            raise AuthError("Not logged in. Use: login <username> <password>")
        session = self._load_sessions().get(session_id)
        if not isinstance(session, dict) or session.get("status") != "online":
            raise AuthError("Not logged in. Use: login <username> <password>")
        return session

    def login(self, username, password):
        users = load_users()
        record = users.get(username) if isinstance(username, str) else None
        valid = False
        if isinstance(record, dict):
            stored = str(record.get("password", "")).encode("utf-8")
            given = str(password).encode("utf-8")
            valid = hmac.compare_digest(stored, given)
        if not valid:
            log_operation(str(username) if username else "-", "LOGIN_FAILED", "-", "FAILED",
                          details="invalid credentials")
            raise AuthError("Login failed: invalid username or password.")

        client_id = f"client_{os.getpid()}"
        with self._sessions_lock():
            sessions = self._live_sessions(self._load_sessions())
            if len(sessions) >= self.max_clients:
                self._save_sessions(sessions)
                raise MaxClientsError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.time(),
            }
            self._save_sessions(sessions)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                      details=f"session={session_id} client={client_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        with self._sessions_lock():
            sessions = self._load_sessions()
            sessions.pop(session_id, None)
            self._save_sessions(sessions)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS", details=f"session={session_id}")

    # ------------------------------------------------------------------ index
    def _load_index(self):
        data = read_json(INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def _index_lock(self):
        return FileLock(
            "file_index",
            owner="proxy",
            timeout=self.timeout,
            wait=5.0,
            busy_message="Metadata store is busy. Please retry later.",
        )

    def _update_index(self, mutate):
        with self._index_lock():
            index = self._load_index()
            result = mutate(index)
            write_json(INDEX_FILE, index)
        return result

    def _set_replicas(self, ident, replicas):
        def mutate(index):
            if ident in index and isinstance(index[ident], dict):
                index[ident]["replicas"] = list(replicas)
        self._update_index(mutate)

    # ------------------------------------------------------------------ helpers
    def _find(self, user, name, index, action):
        own = f"{user}_{name}"
        if own in index and isinstance(index[own], dict):
            return own, index[own]
        candidates = sorted(
            key for key, value in index.items()
            if isinstance(value, dict) and value.get("name") == name
        )
        if not candidates:
            raise FileMissingError("File not found.")
        for ident in candidates:
            meta = index[ident]
            if allowed(user, meta.get("owner"), meta.get("permission", "private"), action):
                return ident, meta
        return candidates[0], index[candidates[0]]

    def _check(self, user, ident, meta, action, ctx):
        permission = meta.get("permission", "private")
        ctx["permission"] = permission
        granted = allowed(user, meta.get("owner"), permission, action)
        log_operation(user, "PERMISSION_CHECK", ident, "GRANTED" if granted else "DENIED",
                      permission, f"action={action}")
        if not granted:
            raise PermissionDeniedError("Permission denied.")

    def _write_all(self, owner, ident, content):
        return [s for s in self.servers if self.storage.write_replica(s, owner, ident, content)]

    def _distribution(self, ident, owner):
        return [s for s in self.servers if self.storage.has_replica(s, owner, ident)]

    def _snapshot(self, ident, owner):
        copies = {s: self.storage.read_replica(s, owner, ident) for s in self.servers}
        counts = {}
        for s in self.servers:
            value = copies[s]
            if value is not None:
                counts[value] = counts.get(value, 0) + 1
        good = max(counts, key=counts.get) if counts else None
        statuses = {}
        for s in self.servers:
            if not self.storage.is_online(s):
                statuses[s] = "OFFLINE"
            elif copies[s] is None:
                statuses[s] = "MISSING"
            elif copies[s] != good:
                statuses[s] = "MISMATCH"
            else:
                statuses[s] = "OK"
        return good, statuses

    def _reconcile(self, ident, owner):
        """Compare replicas, repair missing/mismatched copies when no writer holds the lock."""
        good, statuses = self._snapshot(ident, owner)
        repaired = []
        if good is None or not any(v in ("MISSING", "MISMATCH") for v in statuses.values()):
            return good, statuses, repaired
        try:
            with FileLock(f"file_{ident}", owner="recovery", timeout=self.timeout, wait=0.0):
                good, statuses = self._snapshot(ident, owner)
                if good is None:
                    return good, statuses, repaired
                for s in self.servers:
                    if statuses[s] in ("MISSING", "MISMATCH") and self.storage.write_replica(s, owner, ident, good):
                        statuses[s] = "REPAIRED"
                        repaired.append(s)
        except FileBusyError:
            pass
        return good, statuses, repaired

    def _run(self, session_id, operation, target, func):
        session = self._session(session_id)
        user = session["username"]
        ctx = {"permission": "-", "details": ""}
        queue_path = enqueue_operation(session.get("client_id", "client"), operation, target)
        try:
            result = func(user, ctx)
        except FSError as exc:
            complete_operation(queue_path, "failed")
            log_operation(user, operation, target, "FAILED", ctx["permission"], str(exc))
            raise
        except Exception as exc:
            complete_operation(queue_path, "failed")
            message = f"Operation failed: {exc}"
            log_operation(user, operation, target, "FAILED", ctx["permission"], message)
            raise FSError(message) from exc
        complete_operation(queue_path, "completed")
        log_operation(user, operation, target, "SUCCESS", ctx["permission"], ctx["details"])
        return result

    # ------------------------------------------------------------------ file operations
    def create_file(self, session_id, file_name, permission):
        name = validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise ValidationError("Invalid permission. Use one of: full, writable, readonly, private.")

        def func(user, ctx):
            ident = f"{user}_{name}"
            ctx["permission"] = permission

            def reserve(index):
                if ident in index:
                    raise FSError("File already exists.")
                index[ident] = {
                    "owner": user,
                    "name": name,
                    "permission": permission,
                    "created": time.time(),
                    "size": 0,
                    "replicas": [],
                }

            self._update_index(reserve)
            written = []
            try:
                with FileLock(f"file_{ident}", owner=user, timeout=self.timeout, wait=0.0):
                    written = self._write_all(user, ident, "")
                    if not written:
                        raise FSError("No storage server is available.")

                    def mark(index):
                        if ident in index:
                            index[ident]["replicas"] = list(written)

                    self._update_index(mark)
            except BaseException:
                self.storage.delete_replicas(user, ident)
                self._update_index(lambda index: index.pop(ident, None))
                raise
            ctx["details"] = f"replicas={','.join(written)}"
            return None

        return self._run(session_id, "CREATE_FILE", name, func)

    def read_file(self, session_id, file_name) -> str:
        name = validate_file_name(file_name)

        def func(user, ctx):
            index = self._load_index()
            ident, meta = self._find(user, name, index, "read")
            self._check(user, ident, meta, "read", ctx)
            good, statuses, repaired = self._reconcile(ident, meta.get("owner"))
            if good is None:
                raise FSError("File data is unavailable on all storage servers.")
            replicas = [s for s in self.servers if statuses[s] in ("OK", "REPAIRED")]
            if replicas != meta.get("replicas", []):
                self._set_replicas(ident, replicas)
            if repaired:
                log_operation("system", "RECOVERY", ident, "SUCCESS",
                              details=f"restored_on={','.join(repaired)}")
            ctx["details"] = f"owner={meta.get('owner')} replicas={','.join(replicas)}" + (
                " recovered" if repaired else "")
            return good

        return self._run(session_id, "READ_FILE", name, func)

    def write_file(self, session_id, file_name, content):
        name = validate_file_name(file_name)
        if not isinstance(content, str):
            content = str(content)

        def func(user, ctx):
            index = self._load_index()
            ident, meta = self._find(user, name, index, "write")
            self._check(user, ident, meta, "write", ctx)
            size = len(content.encode("utf-8"))
            if size > self.max_file_bytes:
                raise ValidationError("File exceeds the 500KB size limit.")
            with FileLock(f"file_{ident}", owner=user, timeout=self.timeout, wait=0.0):
                written = self._write_all(meta.get("owner"), ident, content)
                if not written:
                    raise FSError("No storage server is available.")

                def mutate(index_data):
                    if ident in index_data:
                        index_data[ident].update({
                            "size": size,
                            "replicas": list(written),
                            "modified": time.time(),
                        })

                self._update_index(mutate)
            ctx["details"] = f"size={size} replicas={','.join(written)}"
            return None

        return self._run(session_id, "WRITE_FILE", name, func)

    def delete_file(self, session_id, file_name):
        name = validate_file_name(file_name)

        def func(user, ctx):
            index = self._load_index()
            ident, meta = self._find(user, name, index, "delete")
            self._check(user, ident, meta, "delete", ctx)
            owner = meta.get("owner")
            with FileLock(f"file_{ident}", owner=user, timeout=self.timeout, wait=0.0):
                self.storage.delete_replicas(owner, ident)
                self._update_index(lambda index_data: index_data.pop(ident, None))
            ctx["details"] = f"owner={owner}"
            return None

        return self._run(session_id, "DELETE_FILE", name, func)

    def list_files(self, session_id, owner=None):
        def func(user, ctx):
            target = owner or user
            index = self._load_index()
            rows = []
            for ident in sorted(index):
                meta = index[ident]
                if not isinstance(meta, dict) or meta.get("owner") != target:
                    continue
                permission = meta.get("permission", "private")
                if not allowed(user, target, permission, "read"):
                    continue
                rows.append({
                    "identifier": ident,
                    "file": meta.get("name"),
                    "owner": target,
                    "permission": permission,
                    "size": meta.get("size", 0),
                    "replicas": self._distribution(ident, target),
                })
            ctx["details"] = f"owner={target} count={len(rows)}"
            return rows

        return self._run(session_id, "LIST_FILES", owner or "*", func)

    def search_files(self, session_id, keyword):
        kw = str(keyword).lower()

        def func(user, ctx):
            index = self._load_index()
            found = {}
            for server in self.servers:
                for _owner, ident in self.storage.list_replica_files(server):
                    found.setdefault(ident, []).append(server)
            rows = []
            for ident in sorted(found):
                meta = index.get(ident)
                if not isinstance(meta, dict):
                    continue
                name = str(meta.get("name", ""))
                if kw not in name.lower():
                    continue
                permission = meta.get("permission", "private")
                if not allowed(user, meta.get("owner"), permission, "read"):
                    continue
                rows.append({
                    "identifier": ident,
                    "file": name,
                    "owner": meta.get("owner"),
                    "permission": permission,
                    "servers": found[ident],
                })
            ctx["details"] = f"keyword={kw} matches={len(rows)}"
            return rows

        return self._run(session_id, "SEARCH_FILES", keyword, func)

    def integrity_check(self, session_id=None):
        index = self._load_index()
        report = []
        for ident in sorted(index):
            meta = index[ident]
            if not isinstance(meta, dict):
                continue
            owner = meta.get("owner")
            good, statuses, repaired = self._reconcile(ident, owner)
            if good is None:
                status = "LOST"
            else:
                replicas = [s for s in self.servers if statuses[s] in ("OK", "REPAIRED")]
                if replicas != meta.get("replicas", []):
                    self._set_replicas(ident, replicas)
                values = set(statuses.values())
                if repaired:
                    status = "RECOVERED"
                elif "MISMATCH" in values:
                    status = "INCONSISTENT"
                elif "OFFLINE" in values or "MISSING" in values:
                    status = "DEGRADED"
                else:
                    status = "CONSISTENT"
            log_operation("system", "INTEGRITY_CHECK", ident, status)
            report.append({"file": ident, "owner": owner, "replicas": dict(statuses), "status": status})
        return report

    def status(self, session_id=None):
        sessions = self._live_sessions(self._load_sessions())
        active = [
            {
                "client_id": s.get("client_id"),
                "username": s.get("username"),
                "pid": s.get("pid"),
                "login_time": s.get("login_time"),
            }
            for s in sessions.values()
        ]
        servers = {}
        for server in self.servers:
            online = self.storage.is_online(server)
            count = len(self.storage.list_replica_files(server)) if online else 0
            servers[server] = {"status": "online" if online else "offline", "files": count}
        index = self._load_index()
        distribution = []
        for ident in sorted(index):
            meta = index[ident]
            if isinstance(meta, dict):
                distribution.append({
                    "file": ident,
                    "owner": meta.get("owner"),
                    "servers": self._distribution(ident, meta.get("owner")),
                })
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "storage_servers": servers,
            "file_distribution": distribution,
        }
