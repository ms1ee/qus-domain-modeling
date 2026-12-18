"""Proxy server: authentication, permission checks, locking, caching support and storage access."""
import os
import re
import shutil
from contextlib import contextmanager

from distributed_fs.access import PERMISSION_LEVELS, check_access, log_permission_check
from distributed_fs.config_store import ensure_default_configs, load_system_config, load_users
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.logger import log_operation
from distributed_fs.opqueue import complete_operation, enqueue_operation
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, PERMISSIONS_FILE, SERVERS_DIR, ensure_layout
from distributed_fs.session import SessionStore
from distributed_fs.storage import StorageManager, sha256_bytes

NAME_PATTERN = re.compile(r"^[A-Za-z0-9_\-][A-Za-z0-9._\-]{0,99}$")


class Proxy:
    """Central coordinator between client processes and storage servers."""

    def __init__(self):
        ensure_default_configs()
        ensure_layout()
        self.system_config = load_system_config()
        self.storage = StorageManager(self.system_config.get("storage_servers"))
        self.sessions = SessionStore(self.system_config.get("max_clients", 3))
        self.timeout = int(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))

    # ------------------------------------------------------------------ helpers

    def _session_user(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise FSError("Not logged in. Please use the login command.", 401)
        return info

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).", 400)

    def _load_index(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _update_index(self, mutate):
        lock = FileLock("permissions_index", str(os.getpid()), timeout=self.timeout, wait=5)
        if not lock.acquire():
            raise FSError("Metadata store is busy, please retry later.", 503)
        try:
            index = self._load_index()
            mutate(index)
            write_json(PERMISSIONS_FILE, index)
        finally:
            lock.release()

    @contextmanager
    def _file_lock(self, file_id):
        lock = FileLock(file_id, str(os.getpid()), timeout=self.timeout, wait=0)
        if not lock.acquire():
            raise FSError("File is being written by another process, please retry later.", 423)
        try:
            yield
        finally:
            lock.release()

    def _exists(self, meta, file_id):
        return bool(self.storage.present_servers(meta["owner"], file_id))

    def _resolve(self, user, file_name):
        """Find the file for a name: the user's own file first, otherwise another user's file."""
        index = self._load_index()
        own_id = f"{user}_{file_name}"
        own = index.get(own_id)
        if isinstance(own, dict) and own.get("owner") == user and self._exists(own, own_id):
            return own_id, own
        for file_id in sorted(index):
            meta = index[file_id]
            if not isinstance(meta, dict):
                continue
            if meta.get("name") == file_name and meta.get("owner") != user and self._exists(meta, file_id):
                return file_id, meta
        raise FSError("File not found.", 404)

    def _check(self, user, operation, file_id, meta):
        level = meta.get("permission", "private")
        granted = check_access(user, meta.get("owner"), level, operation)
        log_permission_check(user, operation, file_id, level, granted)
        if not granted:
            raise FSError("Permission denied.", 403)

    def _fetch(self, owner, file_id, checksum):
        """Read verified content, recovering damaged or missing replicas first."""
        states = self.storage.replica_states(owner, file_id, checksum)
        if any(state in ("missing", "corrupt") for state in states.values()):
            repaired = self.storage.heal_file(owner, file_id, checksum)
            if repaired:
                log_operation("system", "REPLICA_RECOVERED", file_id, "SUCCESS", ",".join(repaired))
        data = self.storage.read_verified(owner, file_id, checksum)
        if data is None:
            raise FSError("No verified replica is available for this file.", 500)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise FSError("File is not a valid text file.", 415)

    def _run(self, session_id, operation, target, parameters, fn):
        """Run an operation with queue bookkeeping and operation logging."""
        info = self._session_user(session_id)
        user = info["username"]
        entry = enqueue_operation(info["client_id"], user, operation, target, parameters)
        try:
            result = fn(user)
        except FSError as exc:
            log_operation(user, operation, target, "FAILURE", exc.message)
            complete_operation(entry, exc.code, exc.message)
            raise
        except OSError as exc:
            message = f"I/O error: {exc}"
            log_operation(user, operation, target, "FAILURE", message)
            complete_operation(entry, 500, message)
            raise FSError(message, 500)
        log_operation(user, operation, target, "SUCCESS", info["client_id"])
        complete_operation(entry, 200, "OK")
        return result

    # -------------------------------------------------------- session management

    def login(self, username, password, client_id, pid):
        users = load_users()
        if username not in users or str(users[username]) != str(password):
            log_operation(username, "LOGIN_FAILURE", "-", "FAILURE", client_id)
            raise FSError("Invalid username or password.", 401)
        session_id = self.sessions.create(username, client_id, pid)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", client_id)
        return session_id

    def logout(self, session_id):
        info = self._session_user(session_id)
        self.sessions.remove(session_id)
        log_operation(info["username"], "LOGOUT", "-", "SUCCESS", info["client_id"])
        return "Logged out successfully."

    # ------------------------------------------------------------- file commands

    def create_file(self, session_id, file_name, permission):
        def _do(user):
            self._validate_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use full, writable, readonly or private.", 400)
            file_id = f"{user}_{file_name}"
            with self._file_lock(file_id):
                index = self._load_index()
                existing = index.get(file_id)
                if isinstance(existing, dict) and self._exists(existing, file_id):
                    raise FSError("File already exists.", 409)
                written = self.storage.write_replicas(user, file_id, b"")
                if not written:
                    raise FSError("No storage server is available.", 503)
                meta = {
                    "owner": user,
                    "name": file_name,
                    "permission": permission,
                    "created": _now(),
                    "size": 0,
                    "checksum": sha256_bytes(b""),
                }
                self._update_index(lambda idx: idx.__setitem__(file_id, meta))
            return "File created successfully."

        return self._run(session_id, "CREATE_FILE", file_name, permission, _do)

    def read_file(self, session_id, file_name):
        def _do(user):
            self._validate_name(file_name)
            file_id, meta = self._resolve(user, file_name)
            self._check(user, "read", file_id, meta)
            return self._fetch(meta["owner"], file_id, meta["checksum"])

        return self._run(session_id, "READ_FILE", file_name, "", _do)

    def check_read(self, session_id, file_name):
        """Verify read access and return {'file_id', 'checksum'} (used for cache validation)."""
        user = self._session_user(session_id)["username"]
        self._validate_name(file_name)
        file_id, meta = self._resolve(user, file_name)
        self._check(user, "read", file_id, meta)
        return {"file_id": file_id, "checksum": meta["checksum"]}

    def write_file(self, session_id, file_name, content):
        def _do(user):
            self._validate_name(file_name)
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise FSError("File exceeds the 500KB size limit.", 413)
            file_id, meta = self._resolve(user, file_name)
            self._check(user, "write", file_id, meta)
            with self._file_lock(file_id):
                written = self.storage.write_replicas(meta["owner"], file_id, data)
                if not written:
                    raise FSError("No storage server is available.", 503)
                checksum = sha256_bytes(data)
                updated = dict(meta, size=len(data), checksum=checksum)
                self._update_index(lambda idx: idx.__setitem__(file_id, updated))
            return "File written successfully."

        return self._run(session_id, "WRITE_FILE", file_name, str(len(content)), _do)

    def delete_file(self, session_id, file_name):
        def _do(user):
            self._validate_name(file_name)
            file_id, meta = self._resolve(user, file_name)
            self._check(user, "delete", file_id, meta)
            with self._file_lock(file_id):
                self.storage.delete_replicas(meta["owner"], file_id)
                self._update_index(lambda idx: idx.pop(file_id, None))
            return "File deleted successfully."

        return self._run(session_id, "DELETE_FILE", file_name, "", _do)

    def search_files(self, session_id, keyword):
        """Search file names across all healthy storage servers (readable files only)."""
        def _do(user):
            index = self._load_index()
            needle = str(keyword).lower()
            found = {}
            for server in self.storage.server_names:
                if not self.storage.is_healthy(server):
                    continue
                base = self.storage.server_path(server)
                for owner_entry in os.listdir(base):
                    owner_dir = os.path.join(base, owner_entry)
                    if not os.path.isdir(owner_dir):
                        continue
                    for file_id in os.listdir(owner_dir):
                        if file_id.endswith(".tmp"):
                            continue
                        found.setdefault(file_id, set()).add(server)
            results = []
            for file_id in sorted(found):
                meta = index.get(file_id)
                if not isinstance(meta, dict) or needle not in str(meta.get("name", "")).lower():
                    continue
                if not check_access(user, meta.get("owner"), meta.get("permission"), "read"):
                    continue
                results.append({
                    "file_id": file_id,
                    "owner": meta.get("owner"),
                    "name": meta.get("name"),
                    "servers": sorted(found[file_id]),
                })
            return results

        return self._run(session_id, "SEARCH_FILES", keyword, "", _do)

    def list_files(self, session_id, owner=None):
        """List existing files (optionally of one user) with their distribution status."""
        def _do(user):
            index = self._load_index()
            rows = []
            for file_id in sorted(index):
                meta = index[file_id]
                if not isinstance(meta, dict):
                    continue
                if owner and meta.get("owner") != owner:
                    continue
                servers = self.storage.present_servers(meta.get("owner"), file_id)
                if not servers:
                    continue
                rows.append({
                    "file_id": file_id,
                    "owner": meta.get("owner"),
                    "name": meta.get("name"),
                    "permission": meta.get("permission"),
                    "size": meta.get("size", 0),
                    "servers": servers,
                    "readable": check_access(user, meta.get("owner"), meta.get("permission"), "read"),
                })
            return rows

        return self._run(session_id, "LIST_FILES", owner or "*", "", _do)

    # ---------------------------------------------------------- system commands

    def integrity_check(self):
        """Verify every file's replicas, recover damaged ones, and report consistency."""
        index = self._load_index()
        report = []
        for file_id in sorted(index):
            meta = index[file_id]
            if not isinstance(meta, dict):
                continue
            owner = meta.get("owner")
            checksum = meta.get("checksum", "")
            states = self.storage.replica_states(owner, file_id, checksum)
            if all(state == "missing" for state in states.values()):
                continue
            repaired = []
            if any(state in ("missing", "corrupt") for state in states.values()):
                repaired = self.storage.heal_file(owner, file_id, checksum) or []
                states = self.storage.replica_states(owner, file_id, checksum)
                if repaired:
                    log_operation("system", "REPLICA_RECOVERED", file_id, "SUCCESS", ",".join(repaired))
            ok_count = sum(1 for state in states.values() if state == "ok")
            if ok_count == 0:
                status = "LOST"
            elif all(state == "ok" for state in states.values()):
                status = "CONSISTENT"
            else:
                status = "DEGRADED"
            log_operation("system", "INTEGRITY_CHECK", file_id, status)
            report.append({
                "file_id": file_id,
                "owner": owner,
                "states": states,
                "status": status,
                "repaired": repaired,
            })
        return report

    def file_distribution(self):
        index = self._load_index()
        rows = []
        for file_id in sorted(index):
            meta = index[file_id]
            if not isinstance(meta, dict):
                continue
            servers = self.storage.present_servers(meta.get("owner"), file_id)
            if servers:
                rows.append({"file_id": file_id, "owner": meta.get("owner"), "servers": servers})
        return rows

    def status(self):
        health = self.storage.health_report()
        servers = [
            {"name": name, "status": health[name], "path": self.storage.server_path(name)}
            for name in self.storage.server_names
        ]
        return {
            "clients": self.sessions.list_active(),
            "max_clients": self.system_config.get("max_clients"),
            "servers": servers,
            "files": self.file_distribution(),
        }

    def init_system(self):
        ensure_default_configs()
        ensure_layout()
        log_operation("system", "INIT", "-", "SUCCESS")
        return "System initialized."

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); config/ is preserved."""
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for entry in os.listdir(base):
                path = os.path.join(base, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_layout()
        log_operation("system", "CLEANUP", "-", "SUCCESS")
        return "System cleaned up."


def _now():
    import time
    return time.strftime("%Y-%m-%d %H:%M:%S")
