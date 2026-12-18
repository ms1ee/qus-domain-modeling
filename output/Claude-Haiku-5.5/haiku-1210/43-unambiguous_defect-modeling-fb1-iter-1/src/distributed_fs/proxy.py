"""Proxy server: sessions, permissions, concurrency control, operation queue and storage access."""

import os
import re
import shutil

from distributed_fs.errors import (
    AuthenticationError,
    CapacityError,
    FileBusy,
    FileMissing,
    PermissionDenied,
    SessionError,
    ValidationError,
)
from distributed_fs.json_store import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.permissions import ACTIONS, PermissionStore, is_allowed, normalize_level
from distributed_fs.paths import (
    CLIENTS_DIR,
    DEFAULT_SYSTEM_CONFIG,
    DEFAULT_USERS,
    LOGS_DIR,
    MAX_FILE_SIZE,
    PERMISSIONS_FILE,
    SERVER_IDS,
    SERVERS_DIR,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
    ensure_base_dirs,
)
from distributed_fs.session_store import SessionStore
from distributed_fs.storage import StorageCluster

NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]{0,99}")


def validate_file_name(file_name):
    if not isinstance(file_name, str) or NAME_PATTERN.fullmatch(file_name) is None:
        raise ValidationError(
            "Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters)."
        )
    return file_name


def make_identifier(owner, file_name):
    """File identifier in the {owner_id}_{file_name} format."""
    return f"{owner}_{file_name}"


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError:
            pass


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        self._ensure_default_config()
        self.system_config = self._load_system_config()
        self.storage = StorageCluster()
        self.permissions = PermissionStore()
        self.sessions = SessionStore()
        self.queue = OperationQueue()

    # ------------------------------------------------------------------
    # configuration helpers
    # ------------------------------------------------------------------
    def _ensure_default_config(self):
        if not os.path.isfile(SYSTEM_CONFIG_FILE):
            write_json(SYSTEM_CONFIG_FILE, DEFAULT_SYSTEM_CONFIG)
        if not os.path.isfile(USERS_FILE):
            write_json(USERS_FILE, DEFAULT_USERS)
        if not os.path.isfile(PERMISSIONS_FILE):
            write_json(PERMISSIONS_FILE, {})

    def _load_system_config(self):
        config = dict(DEFAULT_SYSTEM_CONFIG)
        stored = read_json(SYSTEM_CONFIG_FILE, {})
        if isinstance(stored, dict):
            config.update(stored)
        config["storage_servers"] = list(SERVER_IDS)
        config["storage_server_count"] = len(SERVER_IDS)
        config["max_clients"] = int(config["max_clients"])
        config["cache_size"] = int(config["cache_size"])
        config["operation_timeout"] = int(config["operation_timeout"])
        config["max_file_size"] = int(config.get("max_file_size", MAX_FILE_SIZE))
        return config

    def _users(self):
        users = read_json(USERS_FILE, None)
        if not isinstance(users, dict):
            users = DEFAULT_USERS
        return {str(name): str(password) for name, password in users.items()}

    # ------------------------------------------------------------------
    # session and authorization helpers
    # ------------------------------------------------------------------
    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None or session.get("login_status") != "online":
            raise SessionError()
        return session

    def _resolve(self, session, file_name):
        """Find the file: the current user's file first, otherwise another user's file."""
        validate_file_name(file_name)
        username = session["username"]
        owners = [username] + [user for user in sorted(self._users()) if user != username]
        for owner in owners:
            identifier = make_identifier(owner, file_name)
            if self.storage.exists(owner, identifier):
                return owner, identifier
        raise FileMissing("File not found.")

    def _authorize(self, session, owner, identifier, action):
        level = self.permissions.get(identifier)
        allowed = is_allowed(level, owner, session["username"], action)
        verdict = "granted" if allowed else "denied"
        log_operation(session["username"], "PERMISSION_CHECK", identifier, level, f"{verdict} ({action})")
        if not allowed:
            raise PermissionDenied("Permission denied.")
        return level

    def _with_file_lock(self, identifier, owner, func):
        """Exclusive write lock per file. Fails fast when another process holds it."""
        lock = FileLock(f"file_{identifier}", owner, self.system_config["operation_timeout"])
        if not lock.acquire():
            raise FileBusy("File is being written by another process. Please retry later.")
        try:
            return func()
        finally:
            lock.release()

    def _run(self, session, operation, target, func, level="-"):
        """Execute an operation through the operation queue and record the outcome in the log."""
        username = session["username"]
        request_path = self.queue.submit(session["client_id"], operation, target)
        try:
            result = func()
        except Exception as exc:
            code = getattr(exc, "status_code", 500)
            self.queue.complete(request_path, code, str(exc))
            log_operation(username, operation, target, level, f"failed: {exc}")
            raise
        self.queue.complete(request_path, 200, "OK")
        log_operation(username, operation, target, level, "success")
        return result

    def _invalidate_caches(self, file_name):
        """Remove a stale copy of file_name from every active client's local cache."""
        for session in self.sessions.active_sessions():
            cache_dir = session.get("cache_dir")
            if not cache_dir:
                continue
            path = os.path.join(cache_dir, file_name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _distribution(self, owner=None):
        total = len(self.storage.server_ids)
        rows = []
        for entry in self.storage.list_files():
            if owner is not None and entry["owner"] != owner:
                continue
            identifier = entry["identifier"]
            rows.append({
                "name": identifier[len(entry["owner"]) + 1:],
                "owner": entry["owner"],
                "identifier": identifier,
                "permission": self.permissions.get(identifier),
                "size": entry["size"],
                "servers": list(entry["servers"]),
                "replication": f"{len(entry['servers'])}/{total}",
            })
        return rows

    # ------------------------------------------------------------------
    # system operations
    # ------------------------------------------------------------------
    def init_system(self):
        ensure_base_dirs()
        self._ensure_default_config()
        log_operation("system", "INIT_SYSTEM", "-", "-", "success")
        return "System initialized."

    def cleanup(self):
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(base)
        ensure_base_dirs()
        log_operation("system", "CLEANUP", "-", "-", "user data removed")
        return "System cleaned up. User data removed; configuration preserved."

    def config(self):
        return dict(self.system_config)

    def status(self):
        return {
            "clients": self.sessions.active_sessions(),
            "max_clients": self.system_config["max_clients"],
            "servers": self.storage.status(),
            "files": self._distribution(),
        }

    # ------------------------------------------------------------------
    # session operations
    # ------------------------------------------------------------------
    def login(self, username, password, client_id, cache_dir, pid=None):
        users = self._users()
        if username not in users or users[username] != password:
            log_operation(username or "-", "LOGIN_FAILED", "-", "-", "invalid credentials")
            raise AuthenticationError()
        try:
            session_id = self.sessions.add(
                username=username,
                client_id=client_id,
                pid=pid or os.getpid(),
                cache_dir=cache_dir,
                max_clients=self.system_config["max_clients"],
            )
        except CapacityError:
            log_operation(username, "LOGIN_FAILED", "-", "-", "maximum clients reached")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "-", "success")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            return False
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "-", "success")
        return True

    # ------------------------------------------------------------------
    # file operations
    # ------------------------------------------------------------------
    def check_access(self, session_id, file_name, action):
        """Verify permission for an action on a file (used before cache-served operations)."""
        if action not in ACTIONS:
            raise ValidationError("Unsupported action.")
        session = self._session(session_id)
        owner, identifier = self._resolve(session, file_name)
        self._authorize(session, owner, identifier, action)
        return identifier

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        validate_file_name(file_name)
        level = normalize_level(permission)
        if level is None:
            raise ValidationError("Invalid permission level. Use full, writable, readonly or private.")
        identifier = make_identifier(username, file_name)

        def action():
            return self._with_file_lock(
                identifier, username, lambda: self._do_create(username, identifier, file_name, level)
            )

        return self._run(session, "CREATE_FILE", identifier, action, level)

    def _do_create(self, username, identifier, file_name, level):
        if self.storage.exists(username, identifier):
            raise ValidationError("File already exists.")
        self.storage.write_replicas(username, identifier, b"")
        self.permissions.set(identifier, level)
        self._invalidate_caches(file_name)
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        owner, identifier = self._resolve(session, file_name)
        level = self.permissions.get(identifier)

        def action():
            self._authorize(session, owner, identifier, "read")
            data, recovered = self.storage.read(owner, identifier)
            if recovered:
                log_operation(
                    session["username"], "RECOVER_REPLICA", identifier, level,
                    "restored on " + ", ".join(recovered),
                )
            try:
                return data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValidationError("File is not a readable text file.") from exc

        return self._run(session, "READ_FILE", identifier, action, level)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        validate_file_name(file_name)
        if not isinstance(content, str):
            raise ValidationError("File content must be text.")
        data = content.encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise ValidationError("File content exceeds the 500KB limit.")
        owner, identifier = self._resolve(session, file_name)
        level = self.permissions.get(identifier)

        def action():
            self._authorize(session, owner, identifier, "write")
            return self._with_file_lock(
                identifier, username, lambda: self._do_write(owner, identifier, data, file_name)
            )

        return self._run(session, "WRITE_FILE", identifier, action, level)

    def _do_write(self, owner, identifier, data, file_name):
        self.storage.write_replicas(owner, identifier, data)
        self._invalidate_caches(file_name)
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        owner, identifier = self._resolve(session, file_name)
        level = self.permissions.get(identifier)

        def action():
            self._authorize(session, owner, identifier, "delete")
            return self._with_file_lock(
                identifier, username, lambda: self._do_delete(owner, identifier, file_name)
            )

        return self._run(session, "DELETE_FILE", identifier, action, level)

    def _do_delete(self, owner, identifier, file_name):
        self.storage.delete_replicas(owner, identifier)
        self.permissions.remove(identifier)
        self._invalidate_caches(file_name)
        return "File deleted successfully."

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        target = owner or session["username"]
        if target not in self._users():
            raise FileMissing("User not found.")
        return self._run(
            session, "LIST_FILES", target, lambda: self._distribution(owner=target)
        )

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        keyword = (keyword or "").strip()
        if not keyword:
            raise ValidationError("Search keyword is required.")
        needle = keyword.lower()

        def action():
            results = []
            cache_dir = session.get("cache_dir")
            if cache_dir and os.path.isdir(cache_dir):
                for name in sorted(os.listdir(cache_dir)):
                    if needle in name.lower() and os.path.isfile(os.path.join(cache_dir, name)):
                        results.append({
                            "name": name,
                            "owner": "-",
                            "permission": "-",
                            "location": "cache",
                            "accessible": True,
                        })
            for row in self._distribution():
                if needle in row["name"].lower():
                    results.append({
                        "name": row["name"],
                        "owner": row["owner"],
                        "permission": row["permission"],
                        "location": ", ".join(row["servers"]),
                        "accessible": is_allowed(
                            row["permission"], row["owner"], session["username"], "read"
                        ),
                    })
            return results

        return self._run(session, "SEARCH_FILES", keyword, action)

    def integrity_check(self):
        rows = []
        for entry in self.storage.list_files():
            report = self.storage.verify(entry["owner"], entry["identifier"])
            rows.append({
                "identifier": entry["identifier"],
                "owner": entry["owner"],
                "replicas": report["replicas"],
                "consistency": report["consistency"],
                "recovered": report["recovered"],
            })
        log_operation("system", "INTEGRITY_CHECK", "-", "-", f"checked {len(rows)} file(s)")
        return rows
