"""Proxy server: sessions, permission checks, locking, redundancy and storage access."""
import os
import shutil
import time
import uuid
from datetime import datetime

from distributed_fs import access, oplog, opqueue, storage
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    SERVER_NAMES,
    SESSIONS_FILE,
    ensure_layout,
)
from distributed_fs.protocol import FSError
from distributed_fs.settings import ensure_default_configs, load_system_config, load_users

META_LOCK = "metadata"
SESSION_LOCK = "sessions"
MAX_NAME_LENGTH = 128
LOCK_WAIT_SECONDS = 5.0
BUSY_MESSAGE = "File is being written by another process, please retry later."


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _file_lock_name(file_id):
    return f"file_{file_id}"


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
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


def validate_file_name(name):
    if (not name or len(name) > MAX_NAME_LENGTH or name in (".", "..")
            or any(ch in name for ch in '/\\:*?"<>|')):
        raise FSError("Invalid file name.")


class Proxy:
    def __init__(self):
        ensure_default_configs()
        self.system_config = load_system_config()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _timeout(self):
        return self.system_config["operation_timeout"]

    def _load_sessions(self):
        data = read_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_sessions(self, sessions):
        write_json(SESSIONS_FILE, sessions)

    def _require_session(self, session_id):
        session = self.get_session(session_id)
        if session is None:
            raise FSError("Not logged in. Please use the login command first.")
        return session

    def _resolve(self, user, file_name):
        """Own file first, otherwise another user's file with that name."""
        metadata = storage.load_metadata()
        own_id = f"{user}_{file_name}"
        if own_id in metadata:
            return own_id, metadata[own_id]
        for file_id, entry in sorted(metadata.items()):
            if entry.get("name") == file_name:
                return file_id, entry
        raise FSError("File not found.")

    def _read_bytes(self, file_id):
        for _ in range(3):
            entry = storage.load_metadata().get(file_id)
            if entry is None:
                raise FSError("File not found.")
            data, needs_repair = storage.read_valid(file_id, entry)
            if data is not None:
                return data, needs_repair
            time.sleep(0.05)
        raise FSError("No valid replica is available for this file.")

    def _recover(self, file_id):
        """Repair damaged replicas if the file is not being written right now."""
        lock = FileLock(_file_lock_name(file_id), self._timeout())
        if not lock.acquire(wait=0):
            return []
        try:
            entry = storage.load_metadata().get(file_id)
            repaired = storage.repair(file_id, entry) if entry else []
        finally:
            lock.release()
        for server in repaired:
            oplog.log_operation("system", "RECOVER_REPLICA", file_id, "-", f"RECOVERED on {server}")
        return repaired

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def get_session(self, session_id):
        if not session_id:
            return None
        session = self._load_sessions().get(session_id)
        if session is None or session.get("login_status") != "online":
            return None
        return session

    def login(self, username, password):
        user = load_users().get(username)
        if user is None or user.get("password") != password:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "-", "FAILED")
            raise FSError("Invalid username or password.")

        lock = FileLock(SESSION_LOCK, timeout=self._timeout())
        if not lock.acquire(wait=LOCK_WAIT_SECONDS):
            raise FSError("System is busy, please retry later.")
        try:
            sessions = {
                sid: session for sid, session in self._load_sessions().items()
                if _pid_alive(session.get("pid"))
            }
            online = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(online) >= self.system_config["max_clients"]:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": f"client_{os.getpid()}",
                "pid": os.getpid(),
                "username": username,
                "login_status": "online",
                "login_time": _now(),
            }
            self._save_sessions(sessions)
        finally:
            lock.release()
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.get_session(session_id)
        if session is None:
            return
        lock = FileLock(SESSION_LOCK, timeout=self._timeout())
        if not lock.acquire(wait=LOCK_WAIT_SECONDS):
            raise FSError("System is busy, please retry later.")
        try:
            sessions = self._load_sessions()
            sessions.pop(session_id, None)
            self._save_sessions(sessions)
        finally:
            lock.release()
        oplog.log_operation(session["username"], "LOGOUT", "-", "-", "SUCCESS")

    def active_sessions(self):
        return [
            s for s in self._load_sessions().values()
            if s.get("login_status") == "online" and _pid_alive(s.get("pid"))
        ]

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if permission not in access.PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        file_id = f"{user}_{file_name}"

        lock = FileLock(META_LOCK, timeout=self._timeout())
        if not lock.acquire(wait=LOCK_WAIT_SECONDS):
            raise FSError("System is busy, please retry later.")
        try:
            metadata = storage.load_metadata()
            if file_id in metadata:
                raise FSError("File already exists.")
            empty = b""
            replicas = storage.write_replicas(user, file_id, empty)
            metadata[file_id] = {
                "name": file_name,
                "owner": user,
                "created_at": _now(),
                "updated_at": _now(),
                "size": 0,
                "checksum": storage.sha256_hex(empty),
                "replicas": replicas,
            }
            storage.save_metadata(metadata)
            access.set_level(file_id, permission)
        finally:
            lock.release()
        oplog.log_operation(user, "CREATE_FILE", file_id, permission, "SUCCESS")

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        file_id, entry = self._resolve(user, file_name)
        level = access.get_level(file_id)
        if not access.check_permission(user, entry["owner"], file_id, "read"):
            oplog.log_operation(user, "READ_FILE", file_id, level, "DENIED")
            raise FSError("Permission denied.")
        data, needs_repair = self._read_bytes(file_id)
        if needs_repair:
            self._recover(file_id)
        oplog.log_operation(user, "READ_FILE", file_id, level, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        data = content.encode("utf-8")
        if len(data) > self.system_config["max_file_size"]:
            raise FSError("File exceeds the 500KB size limit.")
        file_id, entry = self._resolve(user, file_name)
        level = access.get_level(file_id)
        if not access.check_permission(user, entry["owner"], file_id, "write"):
            oplog.log_operation(user, "WRITE_FILE", file_id, level, "DENIED")
            raise FSError("Permission denied.")

        file_lock = FileLock(_file_lock_name(file_id), timeout=self._timeout())
        if not file_lock.acquire(wait=0):
            oplog.log_operation(user, "WRITE_FILE", file_id, level, "BUSY")
            raise FSError(BUSY_MESSAGE)
        queue_path = opqueue.enqueue(session["client_id"], "WRITE_FILE", file_id)
        try:
            replicas = storage.write_replicas(entry["owner"], file_id, data)
            meta_lock = FileLock(META_LOCK, timeout=self._timeout())
            if not meta_lock.acquire(wait=LOCK_WAIT_SECONDS):
                raise FSError("System is busy, please retry later.")
            try:
                metadata = storage.load_metadata()
                if file_id in metadata:
                    metadata[file_id].update({
                        "size": len(data),
                        "checksum": storage.sha256_hex(data),
                        "replicas": replicas,
                        "updated_at": _now(),
                    })
                    storage.save_metadata(metadata)
            finally:
                meta_lock.release()
            opqueue.complete(queue_path, "done")
        except Exception:
            opqueue.complete(queue_path, "failed")
            raise
        finally:
            file_lock.release()
        oplog.log_operation(user, "WRITE_FILE", file_id, level, "SUCCESS")

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        file_id, entry = self._resolve(user, file_name)
        level = access.get_level(file_id)
        if not access.check_permission(user, entry["owner"], file_id, "delete"):
            oplog.log_operation(user, "DELETE_FILE", file_id, level, "DENIED")
            raise FSError("Permission denied.")

        file_lock = FileLock(_file_lock_name(file_id), timeout=self._timeout())
        if not file_lock.acquire(wait=0):
            oplog.log_operation(user, "DELETE_FILE", file_id, level, "BUSY")
            raise FSError(BUSY_MESSAGE)
        queue_path = opqueue.enqueue(session["client_id"], "DELETE_FILE", file_id)
        try:
            meta_lock = FileLock(META_LOCK, timeout=self._timeout())
            if not meta_lock.acquire(wait=LOCK_WAIT_SECONDS):
                raise FSError("System is busy, please retry later.")
            try:
                metadata = storage.load_metadata()
                removed = metadata.pop(file_id, None)
                if removed is None:
                    raise FSError("File not found.")
                storage.save_metadata(metadata)
                access.remove_level(file_id)
            finally:
                meta_lock.release()
            storage.remove_replicas(file_id, removed["owner"])
            opqueue.complete(queue_path, "done")
        except Exception:
            opqueue.complete(queue_path, "failed")
            raise
        finally:
            file_lock.release()
        oplog.log_operation(user, "DELETE_FILE", file_id, level, "SUCCESS")

    def search(self, session_id, keyword):
        """Search every storage server location. Returns a list of matches."""
        self._require_session(session_id)
        key = keyword.lower()
        found = {}
        for server in SERVER_NAMES:
            root = os.path.join(SERVERS_DIR, server)
            if not os.path.isdir(root):
                continue
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_name in sorted(os.listdir(owner_dir)):
                    if file_name.startswith(".") or key not in file_name.lower():
                        continue
                    row = found.setdefault(file_name, {"file": file_name, "owner": owner, "servers": []})
                    row["servers"].append(server)
        return [found[name] for name in sorted(found)]

    def list_files(self, session_id, owner=None):
        self._require_session(session_id)
        metadata = storage.load_metadata()
        rows = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            if owner and entry.get("owner") != owner:
                continue
            rows.append({
                "file": file_id,
                "name": entry.get("name"),
                "owner": entry.get("owner"),
                "permission": access.get_level(file_id),
                "size": entry.get("size", 0),
                "replicas": storage.file_distribution(file_id, entry),
            })
        return rows

    def integrity_check(self):
        """Verify existence and content of every replica and repair damaged ones."""
        metadata = storage.load_metadata()
        reports = []
        for file_id in sorted(metadata):
            entry = metadata[file_id]
            recovered = []
            statuses = storage.replica_statuses(file_id, entry)
            if not all(status == "OK" for status in statuses.values()):
                lock = FileLock(_file_lock_name(file_id), timeout=self._timeout())
                if lock.acquire(wait=LOCK_WAIT_SECONDS):
                    try:
                        fresh = storage.load_metadata().get(file_id, entry)
                        recovered = storage.repair(file_id, fresh)
                    finally:
                        lock.release()
                    for server in recovered:
                        oplog.log_operation("system", "RECOVER_REPLICA", file_id, "-", f"RECOVERED on {server}")
                    statuses = storage.replica_statuses(file_id, storage.load_metadata().get(file_id, entry))
            consistent = all(status == "OK" for status in statuses.values())
            oplog.log_operation("system", "INTEGRITY_CHECK", file_id, "-",
                                "CONSISTENT" if consistent else "INCONSISTENT")
            reports.append({
                "file": file_id,
                "name": entry.get("name"),
                "owner": entry.get("owner"),
                "consistent": consistent,
                "replicas": statuses,
                "recovered": recovered,
            })
        return reports

    def status(self):
        servers = {
            server: ("healthy" if storage.server_healthy(server) else "unavailable")
            for server in SERVER_NAMES
        }
        metadata = storage.load_metadata()
        files = {
            file_id: storage.file_distribution(file_id, entry)
            for file_id, entry in sorted(metadata.items())
        }
        clients = [
            {
                "client_id": s.get("client_id"),
                "username": s.get("username"),
                "pid": s.get("pid"),
                "login_time": s.get("login_time"),
            }
            for s in self.active_sessions()
        ]
        return {"clients": clients, "servers": servers, "files": files}

    # ------------------------------------------------------------------
    # System management
    # ------------------------------------------------------------------
    def init_system(self):
        ensure_default_configs()
        ensure_layout()

    def cleanup_system(self):
        """Delete user data in servers/, clients/ and logs/. Configuration is kept."""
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
        ensure_layout()
