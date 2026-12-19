"""Proxy server: authentication, sessions, permissions, and file operations."""

import os
import shutil
import time
import uuid
from contextlib import contextmanager

from distributed_fs.errors import (
    AuthenticationError,
    BusyError,
    LimitError,
    NotFoundError,
    PermissionDeniedError,
    StorageError,
    ValidationError,
)
from distributed_fs.filelock import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.permissions import check_access
from distributed_fs.settings import (
    CLIENTS_DIR,
    DEFAULT_SYSTEM,
    DEFAULT_USERS,
    LOGS_DIR,
    MAX_FILE_SIZE,
    METADATA_FILE,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SERVERS_DIR,
    SESSIONS_FILE,
    SYSTEM_FILE,
    TEMP_DIR,
    USERS_FILE,
    ensure_layout,
    load_json,
    save_json,
)
from distributed_fs.storage import (
    checksum,
    delete_replica,
    file_id,
    inspect_replica,
    replica_exists,
    server_available,
    validate_name,
    write_replica,
)


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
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
        self.system_config = dict(DEFAULT_SYSTEM)
        self.system_config.update(load_json(SYSTEM_FILE, {}))
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.operation_timeout = float(self.system_config.get("operation_timeout", 30))

    # ------------------------------------------------------------------ helpers

    def _users(self):
        return load_json(USERS_FILE, {"users": DEFAULT_USERS}).get("users", {})

    def _sessions(self):
        return load_json(SESSIONS_FILE, {})

    def _metadata(self):
        return load_json(METADATA_FILE, {})

    def _permissions(self):
        return load_json(PERMISSIONS_FILE, {})

    @contextmanager
    def _locked(self, resource, wait, message):
        lock = FileLock(resource, stale_after=self.operation_timeout)
        if not lock.acquire(wait=wait):
            raise BusyError(message)
        try:
            yield
        finally:
            lock.release()

    def _file_lock(self, fid):
        return self._locked(
            f"file_{fid}", 0.0,
            "File is being written by another process, please retry later.",
        )

    def _meta_lock(self):
        return self._locked("metadata", 5.0, "System is busy, please retry later.")

    def _session_lock(self):
        return self._locked("sessions", 5.0, "System is busy, please retry later.")

    def _require_session(self, session_id):
        if not session_id:
            raise AuthenticationError("Not logged in.")
        session = self._sessions().get(session_id)
        if session is None:
            raise AuthenticationError("Session is invalid or expired. Please login again.")
        return session

    def _enqueue(self, session, operation, target):
        """Create an operation queue file in temp/ and return its path."""
        os.makedirs(TEMP_DIR, exist_ok=True)
        path = os.path.join(
            TEMP_DIR,
            f"queue_{time.time_ns()}_{session['client_id']}_{operation}_{uuid.uuid4().hex[:6]}.json",
        )
        save_json(path, {
            "client_id": session["client_id"],
            "username": session["username"],
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "status": "queued",
        })
        return path

    def _mark(self, path, status):
        record = load_json(path, {})
        record["status"] = status
        record["finished"] = time.time()
        save_json(path, record)

    @contextmanager
    def _operation(self, session, operation, target):
        """Queue-tracked operation; logs failures and marks queue status."""
        queue_path = self._enqueue(session, operation, target)
        try:
            yield
        except Exception as exc:
            self._mark(queue_path, "failed")
            log_operation(session["username"], operation, target, "failed", str(exc))
            raise
        else:
            self._mark(queue_path, "completed")

    def _resolve(self, username, name):
        """Find the file by name: current user's file first, then another user's."""
        metas = self._metadata()
        own_id = file_id(username, name)
        if own_id in metas:
            return own_id, metas[own_id]
        for fid in sorted(metas):
            if metas[fid].get("name") == name:
                return fid, metas[fid]
        raise NotFoundError("File not found.")

    def _authorize(self, username, owner, fid, operation):
        level = self._permissions().get(fid, "private")
        allowed = check_access(username, owner, level, operation)
        log_operation(
            username, "PERMISSION_CHECK", fid,
            "granted" if allowed else "denied",
            f"operation={operation} permission={level}",
        )
        if not allowed:
            raise PermissionDeniedError("Permission denied.")

    def _write_all(self, owner, fid, data):
        written = []
        for server in SERVER_NAMES:
            if server_available(server):
                write_replica(server, owner, fid, data)
                written.append(server)
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def _repair(self, fid, owner, data, states):
        """Rewrite missing or corrupt replicas from a verified good copy."""
        needs = [
            s for s in SERVER_NAMES
            if states.get(s) in ("missing", "corrupt") and server_available(s)
        ]
        if not needs:
            return []
        lock = FileLock(f"file_{fid}", stale_after=self.operation_timeout)
        if not lock.try_acquire():
            return []  # a writer is active; it will update replicas itself
        repaired = []
        try:
            for server in needs:
                write_replica(server, owner, fid, data)
                repaired.append(server)
        finally:
            lock.release()
        for server in repaired:
            log_operation("system", "RECOVER_REPLICA", fid, "success", f"server={server}")
        return repaired

    def _read_verified(self, fid, owner, expected):
        for _ in range(3):
            states = {}
            good = None
            for server in SERVER_NAMES:
                state, data = inspect_replica(server, owner, fid, expected)
                states[server] = state
                if state == "ok" and good is None:
                    good = data
            if good is not None:
                self._repair(fid, owner, good, states)
                return good.decode("utf-8")
            # A concurrent writer may have updated replicas before metadata.
            time.sleep(0.05)
            meta = self._metadata().get(fid)
            if meta:
                expected = meta["checksum"]
        raise StorageError("No valid replica is available for this file.")

    # ------------------------------------------------------- session management

    def login(self, username, password):
        users = self._users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", None, "failed", "invalid credentials")
            raise AuthenticationError("Invalid username or password.")

        with self._session_lock():
            sessions = {
                sid: s for sid, s in self._sessions().items()
                if _pid_alive(s.get("pid"))
            }
            if len(sessions) >= self.max_clients:
                save_json(SESSIONS_FILE, sessions)
                log_operation(username, "LOGIN_FAILED", None, "failed", "maximum clients reached")
                raise LimitError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "username": username,
                "client_id": f"client_{os.getpid()}",
                "pid": os.getpid(),
                "status": "online",
                "login_time": time.time(),
            }
            save_json(SESSIONS_FILE, sessions)

        log_operation(username, "LOGIN_SUCCESS", None, "success", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        session = self._require_session(session_id)
        with self._session_lock():
            sessions = self._sessions()
            sessions.pop(session_id, None)
            save_json(SESSIONS_FILE, sessions)
        shutil.rmtree(os.path.join(CLIENTS_DIR, session["client_id"]), ignore_errors=True)
        log_operation(session["username"], "LOGOUT", None, "success", f"session={session_id}")
        return session["username"]

    # ---------------------------------------------------------- file operations

    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise ValidationError(
                "Invalid permission level. Use one of: " + ", ".join(PERMISSION_LEVELS) + "."
            )
        fid = file_id(user, file_name)
        with self._operation(session, "CREATE_FILE", file_name):
            with self._file_lock(fid):
                with self._meta_lock():
                    metas = self._metadata()
                    if fid in metas:
                        raise ValidationError("File already exists.")
                    data = b""
                    replicas = self._write_all(user, fid, data)
                    metas[fid] = {
                        "name": file_name,
                        "owner": user,
                        "created": time.time(),
                        "modified": time.time(),
                        "size": 0,
                        "checksum": checksum(data),
                        "replicas": replicas,
                    }
                    save_json(METADATA_FILE, metas)
                    perms = self._permissions()
                    perms[fid] = permission
                    save_json(PERMISSIONS_FILE, perms)
            log_operation(user, "CREATE_FILE", file_name, "success", f"permission={permission}")
        return fid

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        validate_name(file_name)
        with self._operation(session, "READ_FILE", file_name):
            fid, meta = self._resolve(user, file_name)
            self._authorize(user, meta["owner"], fid, "read")
            content = self._read_verified(fid, meta["owner"], meta["checksum"])
            log_operation(user, "READ_FILE", file_name, "success", f"file_id={fid} source=server")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        validate_name(file_name)
        data = content.encode("utf-8")
        if len(data) > MAX_FILE_SIZE:
            raise ValidationError("File exceeds the 500KB size limit.")
        with self._operation(session, "WRITE_FILE", file_name):
            fid, meta = self._resolve(user, file_name)
            self._authorize(user, meta["owner"], fid, "write")
            with self._file_lock(fid):
                with self._meta_lock():
                    metas = self._metadata()
                    current = metas.get(fid)
                    if current is None:
                        raise NotFoundError("File not found.")
                    replicas = self._write_all(current["owner"], fid, data)
                    current.update({
                        "size": len(data),
                        "checksum": checksum(data),
                        "replicas": replicas,
                        "modified": time.time(),
                    })
                    save_json(METADATA_FILE, metas)
            log_operation(user, "WRITE_FILE", file_name, "success", f"file_id={fid} size={len(data)}")

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        validate_name(file_name)
        with self._operation(session, "DELETE_FILE", file_name):
            fid, meta = self._resolve(user, file_name)
            self._authorize(user, meta["owner"], fid, "delete")
            with self._file_lock(fid):
                with self._meta_lock():
                    for server in SERVER_NAMES:
                        delete_replica(server, meta["owner"], fid)
                    metas = self._metadata()
                    metas.pop(fid, None)
                    save_json(METADATA_FILE, metas)
                    perms = self._permissions()
                    perms.pop(fid, None)
                    save_json(PERMISSIONS_FILE, perms)
            log_operation(user, "DELETE_FILE", file_name, "success", f"file_id={fid}")

    def search(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        if not keyword:
            raise ValidationError("Search keyword must not be empty.")
        with self._operation(session, "SEARCH_FILE", keyword):
            metas = self._metadata()
            perms = self._permissions()
            found = {}
            for server in SERVER_NAMES:
                root = os.path.join(SERVERS_DIR, server)
                if not os.path.isdir(root):
                    continue
                for owner in sorted(os.listdir(root)):
                    owner_dir = os.path.join(root, owner)
                    if not os.path.isdir(owner_dir):
                        continue
                    for fname in sorted(os.listdir(owner_dir)):
                        if fname.startswith("."):
                            continue
                        meta = metas.get(fname)
                        name = meta["name"] if meta else fname
                        if keyword.lower() not in name.lower():
                            continue
                        entry = found.setdefault(fname, {
                            "file_id": fname,
                            "name": name,
                            "owner": meta["owner"] if meta else owner,
                            "permission": perms.get(fname, "private"),
                            "servers": [],
                        })
                        entry["servers"].append(server)
            results = [
                entry for _, entry in sorted(found.items())
                if check_access(user, entry["owner"], entry["permission"], "read")
            ]
            log_operation(user, "SEARCH_FILE", keyword, "success", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._require_session(session_id)
        user = session["username"]
        target = owner or user
        metas = self._metadata()
        perms = self._permissions()
        rows = []
        for fid in sorted(metas):
            meta = metas[fid]
            if meta.get("owner") != target:
                continue
            level = perms.get(fid, "private")
            if not check_access(user, target, level, "read"):
                continue
            rows.append({
                "file_id": fid,
                "name": meta.get("name", fid),
                "owner": target,
                "permission": level,
                "size": meta.get("size", 0),
                "replicas": [s for s in SERVER_NAMES if replica_exists(s, target, fid)],
            })
        log_operation(user, "LIST_FILES", target, "success", f"files={len(rows)}")
        return rows

    def integrity_check(self, session_id):
        session = self._require_session(session_id)
        results = []
        for fid, meta in sorted(self._metadata().items()):
            owner = meta["owner"]
            expected = meta["checksum"]
            states = {}
            good = None
            for server in SERVER_NAMES:
                state, data = inspect_replica(server, owner, fid, expected)
                states[server] = state
                if state == "ok" and good is None:
                    good = data
            repaired = []
            if good is not None:
                repaired = self._repair(fid, owner, good, states)
                for server in repaired:
                    states[server] = "repaired"
            if good is None:
                summary = "lost"
            elif all(st in ("ok", "repaired") for st in states.values()):
                summary = "consistent"
            else:
                summary = "degraded"
            results.append({
                "file_id": fid,
                "states": states,
                "repaired": repaired,
                "summary": summary,
            })
        log_operation(session["username"], "INTEGRITY_CHECK", None, "success", f"files={len(results)}")
        return results

    # ------------------------------------------------------------ system status

    def status(self):
        sessions = [
            s for s in self._sessions().values() if _pid_alive(s.get("pid"))
        ]
        servers = {s: ("online" if server_available(s) else "offline") for s in SERVER_NAMES}
        files = {}
        for fid, meta in sorted(self._metadata().items()):
            files[fid] = {
                "owner": meta.get("owner"),
                "replicas": [s for s in SERVER_NAMES if replica_exists(s, meta.get("owner"), fid)],
            }
        return {"active_clients": sessions, "servers": servers, "files": files}

    def get_config(self):
        return {
            "storage_server_count": len(SERVER_NAMES),
            "storage_servers": list(SERVER_NAMES),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config.get("cache_size", 5)),
            "operation_timeout": self.operation_timeout,
        }

    def initialize(self):
        ensure_layout()
        log_operation("system", "INIT", None, "success", "directory structure ensured")

    def cleanup(self):
        """Remove user data while keeping configuration files in config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_layout()
        with self._meta_lock():
            save_json(METADATA_FILE, {})
            save_json(PERMISSIONS_FILE, {})
        log_operation("system", "CLEANUP", None, "success", "user data removed")
