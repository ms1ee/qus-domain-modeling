"""Proxy server: the entry point through which clients reach the storage servers."""

import os
import shutil
import threading

from distributed_fs import permissions
from distributed_fs.config import (
    CLIENTS_DIR,
    LOGS_DIR,
    MAX_FILE_BYTES,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    client_cache_dir,
    ensure_layout,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.locks import locked, operation_queue
from distributed_fs.operation_log import log_operation
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import Storage

INVALID_NAME_CHARS = '/\\:*?"<>|'


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.sessions = SessionStore(self.system_config["max_clients"], self.timeout)
        self.storage = Storage(self.system_config["storage_servers"])
        self.storage.ensure_servers()
        self._records_lock = threading.Lock()
        # (client_id, file_name) -> identifier of the copy held in that client's cache
        self._cache_records = {}

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None or record.get("status") != "online":
            raise FSError("Not logged in. Please login first.")
        return record

    def _username_or_anon(self, session_id):
        if not session_id:
            return "-"
        record = self.sessions.get(session_id)
        return record["username"] if record else "-"

    @staticmethod
    def _guard(user, operation, target, action):
        try:
            result = action()
        except FSError as exc:
            log_operation(user, operation, target, "FAILURE", str(exc))
            raise
        log_operation(user, operation, target, "SUCCESS")
        return result

    @staticmethod
    def _validate_name(name):
        if not name or name in (".", "..") or any(c in name for c in INVALID_NAME_CHARS):
            raise FSError("Invalid file name.")

    def _resolve(self, user, file_name):
        """Return (identifier, owner): the user's own file first, otherwise another user's file."""
        index = self.storage.index()
        own = f"{user}_{file_name}"
        if own in index:
            return own, user
        for identifier in sorted(index):
            entry = index[identifier]
            if entry["name"] == file_name:
                return identifier, entry["owner"]
        raise FSError("File not found.")

    def _check_access(self, user, owner, identifier, action):
        level = permissions.get_level(identifier) or "private"
        allowed = permissions.is_allowed(user, owner, level, action)
        verdict = "GRANTED" if allowed else "DENIED"
        log_operation(
            user, "PERMISSION_CHECK", identifier,
            "SUCCESS" if allowed else "FAILURE",
            f"action={action}; permission={level}; verification={verdict}",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _invalidate(self, file_name):
        """Remove file_name from every client cache and from the cache records."""
        for client_id in range(1, int(self.system_config["max_clients"]) + 1):
            path = os.path.join(client_cache_dir(client_id), file_name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
        with self._records_lock:
            for key in [k for k in self._cache_records if k[1] == file_name]:
                del self._cache_records[key]

    # ------------------------------------------------------------ session ops

    def login(self, username, password):
        users = load_users()
        info = users.get(username)
        if not isinstance(info, dict) or info.get("password") != password:
            log_operation(username or "-", "LOGIN_FAILURE", "-", "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id, client_id = self.sessions.register(username)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILURE", "-", "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client_id={client_id}")
        return {"session_id": session_id, "client_id": client_id, "username": username}

    def logout(self, session_id):
        record = self.sessions.remove(session_id)
        if record is None:
            raise FSError("Not logged in.")
        with self._records_lock:
            for key in [k for k in self._cache_records if k[0] == record["client_id"]]:
                del self._cache_records[key]
        log_operation(record["username"], "LOGOUT", "-", "SUCCESS", f"client_id={record['client_id']}")
        return "Logged out."

    # ------------------------------------------------------------- file ops

    def create_file(self, session_id, file_name, permission):
        s = self._session(session_id)
        user = s["username"]

        def action():
            self._validate_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            identifier = f"{user}_{file_name}"
            with locked(identifier, self.timeout):
                with operation_queue(s["client_id"], "CREATE_FILE", file_name):
                    if self.storage.locations(user, identifier):
                        raise FSError("File already exists.")
                    self.storage.write(user, identifier, "")
                    permissions.set_entry(identifier, user, permission)
            self._invalidate(file_name)
            return "File created successfully."

        return self._guard(user, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        s = self._session(session_id)
        user = s["username"]

        def action():
            with operation_queue(s["client_id"], "READ_FILE", file_name):
                identifier, owner = self._resolve(user, file_name)
                self._check_access(user, owner, identifier, "read")
                content, repaired = self.storage.read(owner, identifier)
            for server in repaired:
                log_operation(user, "RECOVER_REPLICA", identifier, "SUCCESS", f"restored replica on {server}")
            with self._records_lock:
                self._cache_records[(s["client_id"], file_name)] = identifier
            return content

        return self._guard(user, "READ_FILE", file_name, action)

    def check_cache(self, session_id, file_name):
        """Verify read permission for a cache hit.

        Returns True when this client's cached copy of file_name belongs to the file the
        user currently resolves to; False otherwise.
        """
        s = self._session(session_id)
        user = s["username"]
        identifier, owner = self._resolve(user, file_name)
        self._check_access(user, owner, identifier, "read")
        with self._records_lock:
            cached = self._cache_records.get((s["client_id"], file_name))
        return cached == identifier

    def write_file(self, session_id, file_name, content):
        s = self._session(session_id)
        user = s["username"]

        def action():
            if len(content.encode("utf-8")) > MAX_FILE_BYTES:
                raise FSError("File exceeds the 500KB size limit.")
            identifier, owner = self._resolve(user, file_name)
            self._check_access(user, owner, identifier, "write")
            with locked(identifier, self.timeout):
                with operation_queue(s["client_id"], "WRITE_FILE", file_name):
                    self.storage.write(owner, identifier, content)
            self._invalidate(file_name)
            with self._records_lock:
                self._cache_records[(s["client_id"], file_name)] = identifier
            return "File written successfully."

        return self._guard(user, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        s = self._session(session_id)
        user = s["username"]

        def action():
            identifier, owner = self._resolve(user, file_name)
            self._check_access(user, owner, identifier, "delete")
            with locked(identifier, self.timeout):
                with operation_queue(s["client_id"], "DELETE_FILE", file_name):
                    self.storage.delete(owner, identifier)
                    permissions.remove_entry(identifier)
            self._invalidate(file_name)
            return "File deleted successfully."

        return self._guard(user, "DELETE_FILE", file_name, action)

    def search(self, session_id, keyword):
        s = self._session(session_id)
        user = s["username"]

        def action():
            needle = keyword.lower()
            lines = []
            cache_dir = client_cache_dir(s["client_id"])
            if os.path.isdir(cache_dir):
                for name in sorted(os.listdir(cache_dir)):
                    if needle in name.lower():
                        lines.append(f"[cache] {name}")
            index = self.storage.index()
            for identifier in sorted(index):
                entry = index[identifier]
                if needle in entry["name"].lower():
                    level = permissions.get_level(identifier) or "private"
                    lines.append(
                        f"[storage] {entry['name']} owner={entry['owner']} "
                        f"permission={level} replicas={','.join(entry['servers'])}"
                    )
            return lines

        return self._guard(user, "SEARCH", keyword, action)

    def list_files(self, session_id):
        s = self._session(session_id)
        user = s["username"]

        def action():
            index = self.storage.index()
            lines = []
            total = len(self.storage.servers)
            for identifier in sorted(index):
                entry = index[identifier]
                if entry["owner"] != user:
                    continue
                level = permissions.get_level(identifier) or "private"
                first = self.storage.replica_path(entry["servers"][0], entry["owner"], identifier)
                size = os.path.getsize(first)
                meta = permissions.get_entry(identifier) or {}
                status = "fully replicated" if len(entry["servers"]) == total else "degraded"
                lines.append(
                    f"{entry['name']}  permission={level}  size={size}B  "
                    f"replicas={','.join(entry['servers'])} ({status})  "
                    f"created={meta.get('created', '-')}"
                )
            return lines

        return self._guard(user, "LIST_FILES", "-", action)

    # ------------------------------------------------------ system-wide ops

    def integrity_check(self, session_id=None):
        user = self._username_or_anon(session_id)

        def action():
            index = self.storage.index()
            lines = []
            issues = 0
            for identifier in sorted(index):
                entry = index[identifier]
                states = self.storage.check_and_repair(entry["owner"], identifier)
                for server, state in states.items():
                    if state == "REPAIRED":
                        log_operation(user, "RECOVER_REPLICA", identifier, "SUCCESS", f"repaired on {server}")
                values = set(states.values())
                if "REPAIRED" in values:
                    verdict = "repaired"
                    issues += 1
                elif values & {"MISSING", "CORRUPT"}:
                    verdict = "inconsistent"
                    issues += 1
                else:
                    verdict = "consistent"
                detail = ", ".join(f"{srv}={st}" for srv, st in states.items())
                lines.append(f"{entry['name']} (owner={entry['owner']}): {detail} -> {verdict}")
            if not lines:
                lines.append("No files found.")
            lines.append(f"Integrity check finished: {len(index)} file(s), {issues} with issues.")
            return lines

        return self._guard(user, "INTEGRITY_CHECK", "all", action)

    def status(self):
        lines = []
        active = self.sessions.active()
        lines.append(f"Active clients: {len(active)}/{self.system_config['max_clients']}")
        for _sid, rec in active:
            lines.append(
                f"  client{rec.get('client_id')}: user={rec.get('username')} "
                f"since={rec.get('login_time')}"
            )
        index = self.storage.index()
        lines.append("Storage servers:")
        for server in self.storage.servers:
            online = self.storage.is_online(server)
            count = sum(1 for e in index.values() if server in e["servers"])
            lines.append(f"  {server}: {'online' if online else 'offline'}, replicas={count}")
        lines.append("File distribution:")
        if not index:
            lines.append("  (no files)")
        for identifier in sorted(index):
            entry = index[identifier]
            lines.append(f"  {entry['owner']}/{entry['name']}: {', '.join(entry['servers'])}")
        return lines

    def config_info(self):
        cfg = self.system_config
        return [
            f"Storage servers: {len(cfg['storage_servers'])} ({', '.join(cfg['storage_servers'])})",
            f"Maximum clients: {cfg['max_clients']}",
            f"Cache capacity limit: {cfg['cache_size']} files",
            f"Operation timeout: {cfg['operation_timeout']} seconds",
        ]

    def init_system(self):
        ensure_layout()
        self.storage.ensure_servers()
        return "System initialized."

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
        self.storage.ensure_servers()
        with self._records_lock:
            self._cache_records.clear()
        return "System cleaned up."
