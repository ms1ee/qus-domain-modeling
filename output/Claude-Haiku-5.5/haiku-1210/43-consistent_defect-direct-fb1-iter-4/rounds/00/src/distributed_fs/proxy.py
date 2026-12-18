"""Proxy server: sessions, permission checks, locking, queues, and storage access."""
import os
import shutil
import time
import uuid

from distributed_fs import config, paths, permissions
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import load_json, save_json
from distributed_fs.logger import log_event
from distributed_fs.storage import StorageCluster, checksum

MSG_BUSY = "File is being written by another process. Please retry later."
MSG_PERMISSION = "Permission denied."
MSG_MAX_CLIENTS = "Maximum number of clients reached."
MSG_NOT_FOUND = "File not found."
MSG_EXISTS = "File already exists."
MSG_NO_SERVER = "No storage server is available."
MAX_QUEUE_ENTRIES = 100
INVALID_CHARS = set('/\\:*?"<>|')


class FSError(Exception):
    """User-facing error raised by proxy operations."""


def validate_file_name(file_name):
    """Ensure a file name is safe to use as a single path component."""
    if (
        not file_name
        or len(file_name) > 100
        or file_name in (".", "..")
        or file_name.startswith(".")
        or any(ch in INVALID_CHARS for ch in file_name)
        or any(ord(ch) < 32 for ch in file_name)
    ):
        raise FSError("Invalid file name.")
    return file_name


def pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if pid is None or pid <= 0:
        return False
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


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _clear_directory(directory):
    """Remove everything inside a directory but keep the directory itself."""
    if not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)
        return
    for name in os.listdir(directory):
        target = os.path.join(directory, name)
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target)
            else:
                os.remove(target)
        except OSError:
            pass


class Proxy:
    """Central coordinator. State is kept in shared files so that several
    client processes can use it at the same time."""

    def __init__(self):
        self.initialize()

    def initialize(self):
        """Create directories and default configuration, then load settings."""
        paths.ensure_dirs()
        config.ensure_default_config()
        self.system_config = config.load_system_config()
        self.storage = StorageCluster(
            self.system_config["storage_servers"],
            self.system_config["replica_count"],
        )
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.max_clients = int(self.system_config["max_clients"])

    # ------------------------------------------------------------------ helpers

    def _sessions_lock(self):
        return FileLock(paths.SESSIONS_LOCK, True, self.operation_timeout)

    def _store_lock(self):
        return FileLock(paths.STORE_LOCK, True, self.operation_timeout)

    def _load_sessions(self):
        data = load_json(paths.SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _session_alive(self, session):
        try:
            pid = int(session.get("pid"))
        except (TypeError, ValueError, AttributeError):
            return False
        return session.get("status") == "online" and pid_alive(pid)

    def _require_session(self, session_id):
        if not session_id:
            raise FSError("Not logged in. Please login first.")
        session = self._load_sessions().get(session_id)
        if not isinstance(session, dict) or session.get("status") != "online":
            raise FSError("Session is no longer valid. Please login again.")
        return session

    def _load_index(self):
        data = load_json(paths.FILE_INDEX_FILE, {})
        files = data.get("files") if isinstance(data, dict) else None
        return files if isinstance(files, dict) else {}

    def _save_index(self, files):
        save_json(paths.FILE_INDEX_FILE, {"files": files})

    def _resolve(self, files, username, file_name):
        """Own file first, otherwise the first matching file of another user."""
        own = f"{username}_{file_name}"
        if own in files:
            return own
        matches = sorted(fid for fid, meta in files.items() if meta.get("name") == file_name)
        return matches[0] if matches else None

    def _find(self, username, file_name):
        with self._store_lock():
            files = self._load_index()
        file_id = self._resolve(files, username, file_name)
        if file_id is None:
            return None, None
        return file_id, files[file_id]

    def _authorize(self, username, meta, operation, file_name):
        level = meta.get("permission", "private")
        allowed = permissions.check_permission(username, meta["owner"], level, operation)
        log_event(
            username,
            "PERMISSION_CHECK",
            file_name,
            "GRANTED" if allowed else "DENIED",
            f"operation={operation}, permission={level}",
        )
        if not allowed:
            raise FSError(MSG_PERMISSION)

    def _enqueue(self, client_id, operation, file_id):
        entry = {
            "client_id": client_id,
            "timestamp": time.time(),
            "operation": operation,
            "status": "queued",
        }
        with self._store_lock():
            path = paths.queue_path_for_file(file_id)
            entries = load_json(path, [])
            if not isinstance(entries, list):
                entries = []
            entries.append(entry)
            save_json(path, entries[-MAX_QUEUE_ENTRIES:])
        return entry["timestamp"]

    def _complete(self, client_id, file_id, timestamp):
        with self._store_lock():
            path = paths.queue_path_for_file(file_id)
            entries = load_json(path, [])
            if not isinstance(entries, list):
                return
            for entry in reversed(entries):
                if entry.get("timestamp") == timestamp and entry.get("client_id") == client_id:
                    entry["status"] = "finished"
                    break
            save_json(path, entries)

    def _repair(self, file_id, meta):
        states, recovered = self.storage.repair(meta["owner"], file_id, meta["checksum"])
        for server in recovered:
            log_event(meta["owner"], "RECOVER_REPLICA", meta["name"], "SUCCESS", f"server={server}")
        return states, recovered

    @staticmethod
    def _healthy_content(states):
        for state, content in states.values():
            if state == "ok":
                return content
        raise FSError("File data is unavailable: no healthy replica.")

    # ------------------------------------------------------------- session API

    def login(self, username, password):
        """Authenticate and create a session. Returns the session ID."""
        users = config.load_users()
        if username not in users:
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "unknown user")
            raise FSError("User not found.")
        if users[username] != password:
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "incorrect password")
            raise FSError("Incorrect password.")

        pid = os.getpid()
        with self._sessions_lock():
            sessions = self._load_sessions()
            for sid in list(sessions):
                session = sessions[sid]
                if not self._session_alive(session):
                    try:
                        dead_pid = int(session.get("pid"))
                        shutil.rmtree(paths.client_root_dir(dead_pid), ignore_errors=True)
                    except (TypeError, ValueError):
                        pass
                    del sessions[sid]
            active = [s for s in sessions.values() if s.get("status") == "online"]
            if len(active) >= self.max_clients:
                log_event(username, "LOGIN_FAILED", "-", "FAILURE", "maximum clients reached")
                raise FSError(MSG_MAX_CLIENTS)
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": f"client_{pid}",
                "username": username,
                "status": "online",
                "pid": pid,
                "login_time": _now(),
            }
            save_json(paths.SESSIONS_FILE, sessions)
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id[:8]}")
        return session_id

    def logout(self, session_id):
        """Remove a session."""
        if not session_id:
            return
        with self._sessions_lock():
            sessions = self._load_sessions()
            session = sessions.pop(session_id, None)
            if session is not None:
                save_json(paths.SESSIONS_FILE, sessions)
        if session is not None:
            log_event(session.get("username"), "LOGOUT", "-", "SUCCESS", "")

    # -------------------------------------------------------------- file API

    def create_file(self, session_id, file_name, permission="shared"):
        session = self._require_session(session_id)
        username = session["username"]
        validate_file_name(file_name)
        try:
            level = permissions.normalize_permission(permission)
        except ValueError:
            raise FSError("Invalid permission. Use writable, readonly, private, or shared.")
        file_id = f"{username}_{file_name}"
        timestamp = self._enqueue(session.get("client_id"), "CREATE_FILE", file_id)
        try:
            with self._store_lock():
                files = self._load_index()
                if file_id in files:
                    log_event(username, "CREATE_FILE", file_name, "FAILURE", "already exists")
                    raise FSError(MSG_EXISTS)
                replicas = self.storage.replica_servers()
                written = [s for s in replicas if self.storage.write_replica(s, username, file_id, "")]
                if not written:
                    raise FSError(MSG_NO_SERVER)
                now = _now()
                files[file_id] = {
                    "name": file_name,
                    "owner": username,
                    "permission": level,
                    "created": now,
                    "updated": now,
                    "size": 0,
                    "checksum": checksum(""),
                    "replicas": replicas,
                }
                self._save_index(files)
        finally:
            self._complete(session.get("client_id"), file_id, timestamp)
        log_event(username, "CREATE_FILE", file_name, "SUCCESS", f"permission={level}")
        return file_id

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        username = session["username"]
        validate_file_name(file_name)
        file_id, meta = self._find(username, file_name)
        if meta is None:
            log_event(username, "READ_FILE", file_name, "FAILURE", "file not found")
            raise FSError(MSG_NOT_FOUND)
        self._authorize(username, meta, "read", file_name)
        client_id = session.get("client_id")
        timestamp = self._enqueue(client_id, "READ_FILE", file_id)
        try:
            with FileLock(paths.lock_path_for_file(file_id), False, self.operation_timeout):
                states, _recovered = self._repair(file_id, meta)
                content = self._healthy_content(states)
        finally:
            self._complete(client_id, file_id, timestamp)
        log_event(username, "READ_FILE", file_name, "SUCCESS", f"owner={meta['owner']}")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        username = session["username"]
        validate_file_name(file_name)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        file_id, meta = self._find(username, file_name)
        if meta is None:
            log_event(username, "WRITE_FILE", file_name, "FAILURE", "file not found")
            raise FSError(MSG_NOT_FOUND)
        self._authorize(username, meta, "write", file_name)

        lock = FileLock(paths.lock_path_for_file(file_id), True, 0)
        if not lock.acquire():
            log_event(username, "WRITE_FILE", file_name, "BUSY", "locked by another process")
            raise FSError(MSG_BUSY)
        client_id = session.get("client_id")
        try:
            timestamp = self._enqueue(client_id, "WRITE_FILE", file_id)
            try:
                digest = checksum(content)
                written = []
                for server in self.storage.replica_servers():
                    if self.storage.write_replica(server, meta["owner"], file_id, content):
                        written.append(server)
                if not written:
                    raise FSError(MSG_NO_SERVER)
                with self._store_lock():
                    files = self._load_index()
                    if file_id in files:
                        files[file_id].update(
                            size=size, checksum=digest, updated=_now()
                        )
                        self._save_index(files)
            finally:
                self._complete(client_id, file_id, timestamp)
        finally:
            lock.release()
        log_event(username, "WRITE_FILE", file_name, "SUCCESS", f"size={size}")
        return None

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        username = session["username"]
        validate_file_name(file_name)
        file_id, meta = self._find(username, file_name)
        if meta is None:
            log_event(username, "DELETE_FILE", file_name, "FAILURE", "file not found")
            raise FSError(MSG_NOT_FOUND)
        self._authorize(username, meta, "delete", file_name)

        lock = FileLock(paths.lock_path_for_file(file_id), True, 0)
        if not lock.acquire():
            log_event(username, "DELETE_FILE", file_name, "BUSY", "locked by another process")
            raise FSError(MSG_BUSY)
        client_id = session.get("client_id")
        try:
            timestamp = self._enqueue(client_id, "DELETE_FILE", file_id)
            try:
                for server in self.storage.replica_servers():
                    self.storage.delete_replica(server, meta["owner"], file_id)
                with self._store_lock():
                    files = self._load_index()
                    files.pop(file_id, None)
                    self._save_index(files)
            finally:
                self._complete(client_id, file_id, timestamp)
        finally:
            lock.release()
        log_event(username, "DELETE_FILE", file_name, "SUCCESS", f"owner={meta['owner']}")
        return None

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        username = session["username"]
        keyword = (keyword or "").strip()
        if not keyword:
            raise FSError("Please provide a keyword to search.")
        with self._store_lock():
            files = self._load_index()
        located = self.storage.scan()
        needle = keyword.lower()
        results = []
        for file_id, meta in sorted(files.items()):
            if needle not in meta.get("name", "").lower():
                continue
            if not permissions.check_permission(username, meta["owner"], meta["permission"], "read"):
                continue
            results.append({
                "file": meta["name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "locations": sorted(located.get(file_id, [])),
            })
        log_event(username, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        username = session["username"]
        with self._store_lock():
            files = self._load_index()
        located = self.storage.scan()
        rows = []
        for file_id, meta in sorted(files.items()):
            if owner and meta["owner"] != owner:
                continue
            if not permissions.check_permission(username, meta["owner"], meta["permission"], "read"):
                continue
            present = set(located.get(file_id, []))
            distribution = {}
            for server in meta.get("replicas", []):
                if server in present:
                    distribution[server] = "present"
                elif self.storage.is_available(server):
                    distribution[server] = "missing"
                else:
                    distribution[server] = "unavailable"
            rows.append({
                "file": meta["name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "size": meta.get("size", 0),
                "distribution": distribution,
            })
        log_event(username, "LIST_FILES", owner or "-", "SUCCESS", f"count={len(rows)}")
        return rows

    def integrity_check(self, session_id):
        session = self._require_session(session_id)
        username = session["username"]
        with self._store_lock():
            files = self._load_index()
        results = []
        for file_id, meta in sorted(files.items()):
            with FileLock(paths.lock_path_for_file(file_id), False, self.operation_timeout):
                states, recovered = self._repair(file_id, meta)
            ok = sum(1 for state, _ in states.values() if state == "ok")
            total = len(states)
            if ok == total:
                status = "RECOVERED" if recovered else "CONSISTENT"
            elif ok > 0:
                status = "DEGRADED"
            else:
                status = "LOST"
            results.append({
                "file": meta["name"],
                "owner": meta["owner"],
                "status": status,
                "replicas": {server: state for server, (state, _) in states.items()},
            })
        log_event(username, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    def system_status(self):
        """Storage server status, file distribution, and active session count."""
        sessions = self._load_sessions()
        active = [s for s in sessions.values() if self._session_alive(s)]
        located = self.storage.scan()
        counts = {name: 0 for name in self.storage.server_names}
        for servers in located.values():
            for server in servers:
                if server in counts:
                    counts[server] += 1
        servers = {}
        for name in self.storage.server_names:
            available = self.storage.is_available(name)
            if not available:
                log_event(None, "HEALTH_CHECK", name, "FAILURE", "storage server unavailable")
            servers[name] = {
                "state": "ONLINE" if available else "OFFLINE",
                "replicas": counts[name],
            }
        return {
            "active_sessions": len(active),
            "max_clients": self.max_clients,
            "servers": servers,
            "file_count": len(self._load_index()),
        }

    def cleanup(self):
        """Delete all user data while preserving the config/ directory."""
        with self._sessions_lock():
            save_json(paths.SESSIONS_FILE, {})
        with self._store_lock():
            self._save_index({})
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(directory)
        if os.path.isdir(paths.TEMP_DIR):
            for name in os.listdir(paths.TEMP_DIR):
                if name.startswith("queue_"):
                    try:
                        os.remove(os.path.join(paths.TEMP_DIR, name))
                    except OSError:
                        pass
        paths.ensure_dirs()
        log_event(None, "CLEANUP", "-", "SUCCESS", "user data removed")
