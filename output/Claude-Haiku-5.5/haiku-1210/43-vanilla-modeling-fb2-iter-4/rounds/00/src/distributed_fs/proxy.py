"""Proxy server: authentication, sessions, permissions, locking, replication and caching coordination."""
import functools
import os
import shutil

from distributed_fs.config import ensure_config, load_system, load_users, write_json_atomic
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_event
from distributed_fs.opqueue import complete, enqueue
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    MAX_FILE_SIZE,
    METADATA_FILE,
    PERMISSION_LEVELS,
    SERVER_NAMES,
    SERVERS_DIR,
    current_client_id,
    ensure_dirs,
)
from distributed_fs.permissions import check_access, get_level, remove_level, set_level
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import (
    StorageCluster,
    load_metadata,
    now_iso,
    sha256_bytes,
    update_metadata,
)


def _validate_file_name(file_name):
    if (not isinstance(file_name, str) or not file_name.strip()
            or file_name != file_name.strip() or file_name in (".", "..")
            or any(ch in file_name for ch in "/\\:*?\"<>|")):
        raise ValueError("Invalid file name.")


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass


def _audited(operation):
    """Decorator recording success or failure of a file operation in the log."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(self, session_id, file_name, *args, **kwargs):
            session = self.sessions.get(session_id) if session_id else None
            user = session["username"] if session else "-"
            try:
                result = func(self, session_id, file_name, *args, **kwargs)
            except Exception as exc:
                log_event(user, operation, str(file_name), f"FAILED: {exc}")
                raise
            log_event(user, operation, str(file_name), "SUCCESS")
            return result
        return wrapper
    return decorator


class Proxy:
    """Central coordinator between clients and storage servers."""

    def __init__(self):
        ensure_dirs()
        ensure_config()
        config = load_system()
        servers = [str(s) for s in (config.get("storage_servers") or SERVER_NAMES)]
        self.system_config = {
            "storage_servers": servers,
            "storage_server_count": len(servers),
            "max_clients": int(config.get("max_clients", 3)),
            "cache_size": int(config.get("cache_size", 5)),
            "operation_timeout_threshold": int(config.get("operation_timeout_threshold", 30)),
        }
        ensure_dirs(servers)
        self.storage = StorageCluster(servers)
        self.sessions = SessionStore(max_clients=self.system_config["max_clients"])
        self.storage.ensure_server_dirs()

    # ----- helpers -------------------------------------------------------
    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise PermissionError("Not logged in or session expired.")
        return session

    def _file_lock(self, identifier):
        return FileLock(f"file_{identifier}", wait=1.0,
                        busy_message="File is being written by another process, please retry later.")

    @staticmethod
    def _resolve(meta, username, file_name):
        own = f"{username}_{file_name}"
        if own in meta:
            return own
        matches = sorted(k for k, v in meta.items()
                         if isinstance(v, dict) and v.get("file_name") == file_name)
        return matches[0] if matches else None

    @staticmethod
    def _authorize(username, operation, identifier, owner_id):
        level = get_level(identifier)
        if not check_access(username, operation, identifier, owner_id, level):
            raise PermissionError("Permission denied.")
        return level

    def get_config(self):
        return dict(self.system_config)

    # ----- sessions ------------------------------------------------------
    def login(self, username, password):
        """Authenticate and open a session; return the session id."""
        users = load_users()
        if username not in users or users[username] != password:
            log_event(username or "-", "LOGIN_FAILED", "-", "FAILED", details="invalid credentials")
            raise PermissionError("Invalid username or password.")
        try:
            session_id = self.sessions.add(current_client_id(), username, os.getpid())
        except RuntimeError:
            log_event(username, "LOGIN_FAILED", "-", "FAILED", details="maximum clients reached")
            raise
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise PermissionError("Not logged in.")
        self.sessions.remove(session_id)
        log_event(session["username"], "LOGOUT", "-", "SUCCESS")
        return "Logged out."

    # ----- file operations ----------------------------------------------
    @_audited("CREATE_FILE")
    def create_file(self, session_id, file_name, permission="private"):
        session = self._session(session_id)
        username = session["username"]
        _validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise ValueError("Invalid permission level. Use full, writable, readonly or private.")
        identifier = f"{username}_{file_name}"
        with self._file_lock(identifier):
            if identifier in load_metadata():
                raise FileExistsError("File already exists.")
            self.storage.ensure_server_dirs()
            data = b""
            replicas = self.storage.write_all(username, identifier, data)
            entry = {
                "file_name": file_name,
                "owner_id": username,
                "creation_time": now_iso(),
                "modified_time": now_iso(),
                "size": 0,
                "sha256": sha256_bytes(data),
                "replicas": replicas,
            }
            update_metadata(lambda meta: meta.__setitem__(identifier, entry))
            set_level(identifier, permission)
        return "File created successfully."

    @_audited("READ_FILE")
    def read_file(self, session_id, file_name):
        """Return the content of a file (own file first, then other users' files)."""
        session = self._session(session_id)
        username = session["username"]
        meta = load_metadata()
        identifier = self._resolve(meta, username, file_name)
        if identifier is None:
            raise FileNotFoundError("File not found.")
        entry = meta[identifier]
        self._authorize(username, "read", identifier, entry["owner_id"])
        self.storage.ensure_server_dirs()
        info = self.storage.repair(entry["owner_id"], identifier, entry["sha256"])
        if not info["available"]:
            raise IOError("No valid replica available.")
        data = self.storage.read_valid(entry["owner_id"], identifier, entry["sha256"])
        if data is None:
            raise IOError("No valid replica available.")
        return data.decode("utf-8")

    @_audited("WRITE_FILE")
    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        if not isinstance(content, str):
            content = str(content)
        data = content.encode("utf-8")
        if len(data) > MAX_FILE_SIZE:
            raise ValueError("File exceeds the 500KB size limit.")
        meta = load_metadata()
        identifier = self._resolve(meta, username, file_name)
        if identifier is None:
            raise FileNotFoundError("File not found.")
        entry = meta[identifier]
        owner = entry["owner_id"]
        self._authorize(username, "write", identifier, owner)
        with self._file_lock(identifier):
            self.storage.ensure_server_dirs()
            queue_index = enqueue(identifier, session["client_id"], "WRITE_FILE")
            try:
                replicas = self.storage.write_all(owner, identifier, data)
                sha = sha256_bytes(data)

                def apply(m):
                    target = m.get(identifier)
                    if isinstance(target, dict):
                        target.update(size=len(data), sha256=sha,
                                      modified_time=now_iso(), replicas=replicas)

                update_metadata(apply)
                complete(identifier, queue_index, "completed")
            except Exception:
                complete(identifier, queue_index, "failed")
                raise
        return "File written successfully."

    @_audited("DELETE_FILE")
    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        meta = load_metadata()
        identifier = self._resolve(meta, username, file_name)
        if identifier is None:
            raise FileNotFoundError("File not found.")
        owner = meta[identifier]["owner_id"]
        self._authorize(username, "delete", identifier, owner)
        with self._file_lock(identifier):
            queue_index = enqueue(identifier, session["client_id"], "DELETE_FILE")
            try:
                self.storage.remove_replicas(owner, identifier)
                update_metadata(lambda m: m.pop(identifier, None))
                remove_level(identifier)
                complete(identifier, queue_index, "completed")
            except Exception:
                complete(identifier, queue_index, "failed")
                raise
        return "File deleted successfully."

    def list_files(self, session_id):
        """List the current user's files with their replica distribution."""
        session = self._session(session_id)
        username = session["username"]
        self.storage.ensure_server_dirs()
        meta = load_metadata()
        rows = []
        for identifier in sorted(meta):
            entry = meta[identifier]
            if not isinstance(entry, dict) or entry.get("owner_id") != username:
                continue
            states = {s: self.storage.replica_state(s, username, identifier, entry["sha256"])
                      for s in self.storage.server_names}
            rows.append({
                "identifier": identifier,
                "file_name": entry["file_name"],
                "owner_id": username,
                "permission": get_level(identifier),
                "size": entry.get("size", 0),
                "replicas": states,
            })
        log_event(username, "LIST_FILES", "-", f"FOUND {len(rows)}")
        return rows

    def search_files(self, session_id, keyword):
        """Search all storage server locations for files whose name contains keyword."""
        session = self._session(session_id)
        needle = str(keyword).lower()
        meta = load_metadata()
        found = self.storage.scan()
        results = []
        for identifier in sorted(found):
            entry = meta.get(identifier)
            if not isinstance(entry, dict):
                continue
            if needle not in str(entry.get("file_name", "")).lower():
                continue
            results.append({
                "identifier": identifier,
                "file_name": entry["file_name"],
                "owner_id": entry["owner_id"],
                "locations": found[identifier],
                "permission": get_level(identifier),
            })
        log_event(session["username"], "SEARCH_FILE", needle, f"FOUND {len(results)}")
        return results

    # ----- integrity, status, system ------------------------------------
    def integrity_check(self):
        """Verify existence and content of every replica; recover damaged replicas."""
        self.storage.ensure_server_dirs()
        meta = load_metadata()
        results = []
        for identifier in sorted(meta):
            entry = meta[identifier]
            if not isinstance(entry, dict):
                continue
            info = self.storage.repair(entry["owner_id"], identifier, entry["sha256"])
            states = info["states"]
            if info["recovered"]:
                result = "RECOVERED"
            elif all(v == "consistent" for v in states.values()):
                result = "CONSISTENT"
            elif not info["available"]:
                result = "UNRECOVERABLE"
            else:
                result = "DEGRADED"
            log_event("SYSTEM", "INTEGRITY_CHECK", identifier, result,
                      details=",".join(f"{s}={st}" for s, st in sorted(states.items())))
            results.append({
                "identifier": identifier,
                "file_name": entry["file_name"],
                "owner_id": entry["owner_id"],
                "states": states,
                "recovered": info["recovered"],
                "result": result,
            })
        return results

    def status(self):
        """Return active sessions, storage server health and file distribution."""
        self.storage.ensure_server_dirs()
        active = self.sessions.active()
        meta = load_metadata()
        found = self.storage.scan()
        distribution = {s: 0 for s in self.storage.server_names}
        for servers in found.values():
            for server in servers:
                distribution[server] = distribution.get(server, 0) + 1
        return {
            "active_count": len(active),
            "max_clients": self.system_config["max_clients"],
            "active_users": sorted({s["username"] for s in active}),
            "servers": self.storage.health(),
            "distribution": distribution,
            "file_count": len(meta),
        }

    def init_system(self):
        ensure_dirs(self.system_config["storage_servers"])
        ensure_config()
        if not os.path.isfile(METADATA_FILE):
            write_json_atomic(METADATA_FILE, {})
        self.storage.ensure_server_dirs()
        log_event("SYSTEM", "INIT_SYSTEM", "-", "SUCCESS")
        return "System initialized."

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) while keeping config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            _clear_directory(directory)
        ensure_dirs(self.system_config["storage_servers"])
        return "System cleaned up."
