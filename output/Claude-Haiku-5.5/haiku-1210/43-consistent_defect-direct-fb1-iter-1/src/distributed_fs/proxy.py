"""Proxy server: authentication, permission checks, file operations and replication."""

import time

from distributed_fs.auth import UserStore
from distributed_fs.errors import (
    FileBusyError,
    FileExistsFSError,
    FileNotFoundFSError,
    InvalidInputError,
    NotLoggedInError,
    PermissionDeniedError,
    StorageError,
)
from distributed_fs.fsutils import clear_directory, sha256_bytes, valid_file_name
from distributed_fs.locks import file_lock
from distributed_fs.logger import log_event
from distributed_fs.opqueue import record_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    ensure_layout,
    load_system_config,
)
from distributed_fs.permissions import check_access, normalize_level
from distributed_fs.registry import FileRegistry
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        ensure_layout(self.system_config["storage_servers"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.users = UserStore()
        self.sessions = SessionManager(int(self.system_config["max_clients"]))
        self.registry = FileRegistry()
        self.storage = StorageCluster(self.system_config["storage_servers"])

    # ------------------------------------------------------------------ helpers
    def _file_lock(self, ident, timeout=0.0):
        return file_lock(
            f"file_{ident}",
            timeout=timeout,
            stale_after=self.operation_timeout,
            busy_message="File is being written by another process, please retry later.",
        )

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise NotLoggedInError()
        return session

    @staticmethod
    def _check_name(name):
        if not valid_file_name(name):
            raise InvalidInputError(
                "Invalid file name. Use letters, digits, '_', '-', '.' (max 100 characters)."
            )
        return name

    def _check(self, user, operation, ident, entry):
        """Verify permission and record the verification in the operation log."""
        is_owner = entry.get("owner") == user
        level = entry.get("permission", "private")
        granted = check_access(operation, level, is_owner)
        log_event(
            user,
            "PERMISSION_CHECK",
            ident,
            "GRANTED" if granted else "DENIED",
            f"operation={operation} permission={level}",
        )
        return granted

    def _resolve(self, user, name, operation):
        """Find the file a user refers to by name: own file first, then others' files."""
        own = f"{user}_{name}"
        entries = self.registry.all()
        candidates = [i for i, e in entries.items() if e.get("name") == name]
        candidates.sort(key=lambda i: (i != own, i))
        denied = False
        for ident in candidates:
            entry = entries[ident]
            if self._check(user, operation, ident, entry):
                return ident, entry
            denied = True
        if denied:
            raise PermissionDeniedError()
        raise FileNotFoundFSError()

    def _distribution(self, ident, owner):
        result = []
        for server in self.storage.servers:
            if self.storage.is_healthy(server):
                state = "stored" if _is_file(self.storage.replica_path(server, owner, ident)) else "missing"
            else:
                state = "unavailable"
            result.append(f"{server}:{state}")
        return result

    def _read_content(self, ident, entry):
        """Read a verified copy, recovering damaged replicas from good copies."""
        current = entry
        last_error = None
        for attempt in range(3):
            if attempt:
                time.sleep(0.1)
                current = self.registry.get(ident) or current
            owner = current["owner"]
            statuses, good = self.storage.check_replicas(owner, ident, current["checksum"])
            if good is None:
                last_error = StorageError("No valid replica is available.")
                continue
            statuses = self.storage.repair(owner, ident, statuses, good)
            replicas = self.storage.replicas_ok(statuses)
            if sorted(replicas) != sorted(current.get("replicas", [])):
                self.registry.update_fields(ident, replicas=replicas)
            return good.decode("utf-8", errors="replace"), statuses
        raise last_error

    # ------------------------------------------------------------ session ops
    def get_session(self, session_id):
        return self.sessions.get(session_id) if session_id else None

    def login(self, username, password, client_id):
        """Returns (session_id, message); session_id is None on failure."""
        if not self.users.exists(username):
            log_event(username, "LOGIN_FAILED", None, "FAILURE", "reason=unknown_user")
            return None, "Unknown username."
        if not self.users.authenticate(username, password):
            log_event(username, "LOGIN_FAILED", None, "FAILURE", "reason=bad_password")
            return None, "Incorrect password."
        session_id, message = self.sessions.open_session(username, client_id)
        if session_id is None:
            log_event(username, "LOGIN_FAILED", None, "FAILURE", "reason=max_clients")
            return None, message
        log_event(username, "LOGIN_SUCCESS", None, "SUCCESS", f"session={session_id}")
        return session_id, "Login successful."

    def logout(self, session_id):
        session = self.get_session(session_id)
        if session is None:
            return False
        self.sessions.close_session(session_id)
        log_event(session["username"], "LOGOUT", None, "SUCCESS")
        return True

    # -------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        name = self._check_name(file_name)
        level = normalize_level(permission)
        if level is None:
            raise InvalidInputError("Invalid permission. Use writable, readonly, or private.")
        ident = f"{user}_{name}"
        with self._file_lock(ident):
            if self.registry.get(ident) is not None:
                log_event(user, "CREATE_FILE", ident, "FAILURE", "reason=exists")
                raise FileExistsFSError()
            replicas = self.storage.write_replicas(user, ident, b"")
            now = time.time()
            self.registry.put(ident, {
                "owner": user,
                "name": name,
                "permission": level,
                "created": now,
                "modified": now,
                "size": 0,
                "checksum": sha256_bytes(b""),
                "replicas": replicas,
            })
        log_event(user, "CREATE_FILE", ident, "SUCCESS", f"permission={level}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        name = self._check_name(file_name)
        ident, entry = self._resolve(user, name, "read")
        content, _ = self._read_content(ident, entry)
        log_event(user, "READ_FILE", ident, "SUCCESS", f"size={len(content.encode('utf-8'))}")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        name = self._check_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise InvalidInputError("File exceeds the 500KB size limit.")
        ident, entry = self._resolve(user, name, "write")
        try:
            with self._file_lock(ident):
                replicas = self.storage.write_replicas(entry["owner"], ident, data)
                self.registry.update_fields(
                    ident,
                    size=len(data),
                    checksum=sha256_bytes(data),
                    replicas=replicas,
                    modified=time.time(),
                )
        except FileBusyError:
            log_event(user, "WRITE_FILE", ident, "BUSY")
            raise
        record_operation(ident, session["client_id"], "WRITE", user, self.operation_timeout)
        log_event(user, "WRITE_FILE", ident, "SUCCESS", f"size={len(data)}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        name = self._check_name(file_name)
        ident, entry = self._resolve(user, name, "delete")
        with self._file_lock(ident):
            self.storage.delete_replicas(entry["owner"], ident)
            self.registry.remove(ident)
        record_operation(ident, session["client_id"], "DELETE", user, self.operation_timeout)
        log_event(user, "DELETE_FILE", ident, "SUCCESS")
        return "File deleted successfully."

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        kw = keyword.lower()
        results = []
        entries = self.registry.all()
        for ident in sorted(entries):
            entry = entries[ident]
            if kw not in ident.lower() and kw not in str(entry.get("name", "")).lower():
                continue
            if not self._check(user, "read", ident, entry):
                continue
            locations = [
                s for s in self.storage.servers
                if _is_file(self.storage.replica_path(s, entry["owner"], ident))
            ]
            results.append({
                "identifier": ident,
                "name": entry.get("name"),
                "owner": entry.get("owner"),
                "permission": entry.get("permission"),
                "locations": locations,
            })
        log_event(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        rows = []
        entries = self.registry.all()
        for ident in sorted(entries):
            entry = entries[ident]
            if entry.get("owner") != target:
                continue
            if not self._check(user, "read", ident, entry):
                continue
            dist = ", ".join(self._distribution(ident, target))
            rows.append(
                f"{entry.get('name')}  owner={target}  permission={entry.get('permission')}  "
                f"size={entry.get('size', 0)}B  replicas[{dist}]"
            )
        log_event(user, "LIST_FILES", target, "SUCCESS", f"count={len(rows)}")
        if not rows:
            return [f"No files found for {target}."]
        return [f"Files of {target}:"] + rows

    def integrity_check(self, session_id):
        session = self._session(session_id)
        user = session["username"]
        lines = []
        entries = self.registry.all()
        for ident in sorted(entries):
            entry = entries[ident]
            if not self._check(user, "read", ident, entry):
                continue
            owner = entry["owner"]
            statuses, good = self.storage.check_replicas(owner, ident, entry["checksum"])
            if good is None:
                result = "UNRECOVERABLE"
            else:
                healthy_before = all(st == "OK" for st in statuses.values())
                statuses = self.storage.repair(owner, ident, statuses, good)
                ok_now = self.storage.replicas_ok(statuses)
                if len(ok_now) == len(self.storage.servers):
                    result = "CONSISTENT" if healthy_before else "RECOVERED"
                else:
                    result = "DEGRADED"
                self.registry.update_fields(ident, replicas=ok_now)
            detail = ", ".join(f"{s}={st}" for s, st in statuses.items())
            lines.append(f"{ident}: {detail} -> {result}")
        log_event(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(lines)}")
        return lines or ["No files to check."]

    # ----------------------------------------------------------- system ops
    def status_lines(self):
        lines = [f"Active Sessions: {self.sessions.active_count()} / {self.sessions.max_clients}"]
        for session in self.sessions.list_sessions():
            lines.append(f"  {session.get('username')} (client {session.get('client_id')})")
        lines.append("Storage servers:")
        for server, state in self.storage.health().items():
            count = self.storage.count_files(server)
            lines.append(f"  {server}: {state}, {count} replica file(s)")
        lines.append("File distribution:")
        entries = self.registry.all()
        if not entries:
            lines.append("  (no files)")
        for ident in sorted(entries):
            entry = entries[ident]
            lines.append(f"  {ident}: " + ", ".join(self._distribution(ident, entry["owner"])))
        return lines

    def config_lines(self):
        cfg = self.system_config
        return [
            f"Storage servers: {len(cfg['storage_servers'])} ({', '.join(cfg['storage_servers'])})",
            f"Maximum clients: {cfg['max_clients']}",
            f"Cache capacity limit: {cfg['cache_size']} files per client",
            f"Operation timeout threshold: {cfg['operation_timeout']} seconds",
        ]

    def init_system(self):
        ensure_layout(self.system_config["storage_servers"])
        log_event("-", "INIT_SYSTEM", "-", "SUCCESS")
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            clear_directory(directory)
        ensure_layout(self.system_config["storage_servers"])
        self.registry.reset()
        log_event("-", "CLEANUP", "-", "SUCCESS")
        return "System cleaned up."


def _is_file(path):
    import os
    return os.path.isfile(path)
