"""Proxy server: authentication, sessions, permission checks and storage coordination."""

import os
import time
import uuid
from contextlib import contextmanager

from distributed_fs.common import (
    DEFAULT_SYSTEM,
    DEFAULT_USERS,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
    STORAGE_SERVERS,
    SYSTEM_FILE,
    TEMP_DIR,
    USERS_FILE,
    FSError,
    ensure_layout,
    log_operation,
    now_str,
    read_json,
    read_text,
    sha256_text,
    validate_file_name,
    write_json_atomic,
    write_text_atomic,
)
from distributed_fs.locking import acquire_lock, release_lock


def permission_allows(user, owner, level, operation):
    """Decide whether `user` may perform `operation` ('read', 'write', 'delete') on a file.

    - The owner always has full access.
    - full:     every user may read, write and delete.
    - writable: every user may read and write; only the owner may delete.
    - readonly: every user may read; only the owner may write or delete.
    - private:  only the owner may access the file.
    """
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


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


class Proxy:
    """Coordinates users, sessions, permissions, operation queues and storage servers."""

    def __init__(self):
        ensure_layout()
        self.system_config = dict(DEFAULT_SYSTEM)
        loaded = read_json(SYSTEM_FILE, DEFAULT_SYSTEM)
        if isinstance(loaded, dict):
            self.system_config.update(loaded)
        self.system_config["storage_servers"] = list(STORAGE_SERVERS)
        self.system_config["storage_server_count"] = len(STORAGE_SERVERS)
        self.system_config["cache_size"] = int(self.system_config["cache_size"])
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.lock_owner = f"proxy-pid-{os.getpid()}"

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        users = read_json(USERS_FILE, DEFAULT_USERS)
        if username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "unknown user")
            raise FSError("User does not exist.")
        if users[username].get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
            raise FSError("Incorrect password.")

        def register(sessions):
            online = [s for s in sessions.values() if s.get("status") == "online"]
            if len(online) >= self.max_clients:
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "username": username,
                "client_id": client_id,
                "status": "online",
                "pid": os.getpid(),
                "login_time": now_str(),
            }
            return session_id

        try:
            session_id = self._modify_sessions(register)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        info = self._get_session(session_id)
        self._modify_sessions(lambda sessions: sessions.pop(session_id, None))
        log_operation(info["username"], "LOGOUT", "-", "SUCCESS", f"client={info['client_id']}")

    def _get_session(self, session_id):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        info = sessions.get(session_id) if session_id else None
        if not info or info.get("status") != "online" or not _pid_alive(info.get("pid")):
            raise FSError("Not logged in or session expired. Please login.")
        result = dict(info)
        result["session_id"] = session_id
        return result

    def _modify_sessions(self, mutate):
        with self._store_lock("sessions"):
            data = read_json(SESSIONS_FILE, {})
            sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
            for sid in list(sessions):
                if not _pid_alive(sessions[sid].get("pid")):
                    del sessions[sid]
            result = mutate(sessions)
            write_json_atomic(SESSIONS_FILE, {"sessions": sessions})
            return result

    @contextmanager
    def _store_lock(self, name, wait=5.0):
        resource = f"store_{name}"
        if not acquire_lock(resource, self.lock_owner, self.operation_timeout, wait=wait):
            raise FSError("System is busy, please retry later.")
        try:
            yield
        finally:
            release_lock(resource, self.lock_owner)

    # ------------------------------------------------------------------
    # Operation queue (temp/ files, kept after completion)
    # ------------------------------------------------------------------
    def _enqueue(self, info, operation, target):
        name = f"queue_{time.time_ns()}_{info['client_id']}.json"
        path = os.path.join(TEMP_DIR, name)
        entry = {
            "client_id": info["client_id"],
            "username": info["username"],
            "request_timestamp": time.time(),
            "request_time": now_str(),
            "operation_type": operation,
            "target_file": target,
            "status": "queued",
        }
        write_json_atomic(path, entry)
        return path

    @staticmethod
    def _finish(queue_path, status):
        if not queue_path:
            return
        entry = read_json(queue_path, {})
        if isinstance(entry, dict):
            entry["status"] = status
            entry["finished_at"] = now_str()
            write_json_atomic(queue_path, entry)

    def _execute(self, user, operation, target, action, queue_path=None):
        try:
            result = action()
        except FSError as exc:
            self._finish(queue_path, "failed")
            log_operation(user, operation, target, "FAILED", str(exc))
            raise
        self._finish(queue_path, "completed")
        log_operation(user, operation, target, "SUCCESS")
        return result

    def _run(self, session_id, operation, target, action):
        info = self._get_session(session_id)
        user = info["username"]
        queue_path = self._enqueue(info, operation, target)
        return self._execute(user, operation, target, lambda: action(user), queue_path)

    def _run_system(self, operation, target, action):
        return self._execute("system", operation, target, action)

    # ------------------------------------------------------------------
    # Public file operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        return self._run(
            session_id, "CREATE_FILE", file_name,
            lambda user: self._do_create(user, file_name, permission),
        )

    def write_file(self, session_id, file_name, content):
        return self._run(
            session_id, "WRITE_FILE", file_name,
            lambda user: self._do_write(user, file_name, content),
        )

    def read_file(self, session_id, file_name):
        return self._run(
            session_id, "READ_FILE", file_name,
            lambda user: self._do_read(user, file_name),
        )

    def delete_file(self, session_id, file_name):
        return self._run(
            session_id, "DELETE_FILE", file_name,
            lambda user: self._do_delete(user, file_name),
        )

    def authorize_read(self, session_id, file_name):
        """Verify that the session user may read the file (used before cache lookups)."""
        info = self._get_session(session_id)
        user = info["username"]
        owner, fid = self._resolve(user, file_name)
        self._check_permission(user, owner, fid, "read")
        return fid

    def list_files(self, session_id, target_user):
        return self._run(
            session_id, "LIST_FILES", target_user,
            lambda user: self._do_list(user, target_user),
        )

    def search_files(self, session_id, keyword):
        return self._run(
            session_id, "SEARCH_FILES", keyword,
            lambda user: self._do_search(user, keyword),
        )

    def integrity_check(self):
        return self._run_system("INTEGRITY_CHECK", "*", self._do_integrity)

    def system_status(self):
        return self._run_system("STATUS", "-", self._do_status)

    # ------------------------------------------------------------------
    # Operation implementations
    # ------------------------------------------------------------------
    def _do_create(self, user, file_name, permission):
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Choose from: full, writable, readonly, private.")
        fid = f"{user}_{file_name}"
        with self._file_lock(fid, user):
            if fid in read_json(PERMISSIONS_FILE, {}) and self._replicas_of(user, fid):
                raise FSError("File already exists.")
            self._store_content(user, fid, "")
            self._set_permission(fid, permission)
        return fid

    def _do_write(self, user, file_name, content):
        owner, fid = self._resolve(user, file_name)
        self._check_permission(user, owner, fid, "write")
        if len(content.encode("utf-8")) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        with self._file_lock(fid, user):
            self._store_content(owner, fid, content)
        return fid

    def _do_read(self, user, file_name):
        owner, fid = self._resolve(user, file_name)
        self._check_permission(user, owner, fid, "read")
        return self._load_content(owner, fid)

    def _do_delete(self, user, file_name):
        owner, fid = self._resolve(user, file_name)
        self._check_permission(user, owner, fid, "delete")
        with self._file_lock(fid, user):
            for srv in STORAGE_SERVERS:
                path = self._replica_path(srv, owner, fid)
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
            self._set_permission(fid, None)
        return fid

    def _do_list(self, user, target):
        users = read_json(USERS_FILE, DEFAULT_USERS)
        if target not in users:
            raise FSError("User does not exist.")
        perms = read_json(PERMISSIONS_FILE, {})
        results = []
        for fid in sorted(perms):
            owner = self._owner_of(fid, users)
            if owner is None or owner != target:
                continue
            servers = self._replicas_of(owner, fid)
            if not servers:
                continue
            level = perms[fid]
            if not permission_allows(user, owner, level, "read"):
                continue
            results.append(self._describe(owner, fid, level, servers))
        return results

    def _do_search(self, user, keyword):
        users = read_json(USERS_FILE, DEFAULT_USERS)
        perms = read_json(PERMISSIONS_FILE, {})
        needle = keyword.lower()
        results = []
        for fid in sorted(perms):
            owner = self._owner_of(fid, users)
            if owner is None:
                continue
            name = fid[len(owner) + 1:]
            if needle not in name.lower():
                continue
            servers = self._replicas_of(owner, fid)
            if not servers:
                continue
            level = perms[fid]
            if not permission_allows(user, owner, level, "read"):
                continue
            results.append(self._describe(owner, fid, level, servers))
        return results

    def _do_integrity(self):
        users = read_json(USERS_FILE, DEFAULT_USERS)
        perms = read_json(PERMISSIONS_FILE, {})
        results = []
        for fid in sorted(perms):
            owner = self._owner_of(fid, users)
            if owner is None:
                continue
            results.append(self._check_one(owner, fid))
        return results

    def _do_status(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions", {}) if isinstance(data, dict) else {}
        active = []
        for sid in sorted(sessions):
            info = sessions[sid]
            if info.get("status") == "online" and _pid_alive(info.get("pid")):
                active.append({
                    "session_id": sid[:8],
                    "username": info.get("username"),
                    "client_id": info.get("client_id"),
                    "login_time": info.get("login_time"),
                })
        servers = {
            srv: ("healthy" if self._healthy(srv) else "unavailable")
            for srv in STORAGE_SERVERS
        }
        users = read_json(USERS_FILE, DEFAULT_USERS)
        perms = read_json(PERMISSIONS_FILE, {})
        distribution = []
        for fid in sorted(perms):
            owner = self._owner_of(fid, users)
            if owner is None:
                continue
            distribution.append({
                "file_id": fid,
                "owner": owner,
                "servers": self._replicas_of(owner, fid),
            })
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "storage_servers": servers,
            "files": distribution,
        }

    # ------------------------------------------------------------------
    # Permission helpers
    # ------------------------------------------------------------------
    def _check_permission(self, user, owner, fid, operation):
        level = read_json(PERMISSIONS_FILE, {}).get(fid, "private")
        granted = permission_allows(user, owner, level, operation)
        log_operation(
            user,
            "PERMISSION_CHECK",
            fid,
            "GRANTED" if granted else "DENIED",
            f"requested={operation} permission={level}",
        )
        if not granted:
            raise FSError("Permission denied.")

    def _set_permission(self, fid, level):
        with self._store_lock("permissions"):
            perms = read_json(PERMISSIONS_FILE, {})
            if level is None:
                perms.pop(fid, None)
            else:
                perms[fid] = level
            write_json_atomic(PERMISSIONS_FILE, perms)

    # ------------------------------------------------------------------
    # Name resolution and file locks
    # ------------------------------------------------------------------
    def _resolve(self, user, file_name):
        """Return (owner, file_id): the user's own file first, otherwise another user's file."""
        validate_file_name(file_name)
        perms = read_json(PERMISSIONS_FILE, {})
        users = read_json(USERS_FILE, DEFAULT_USERS)
        order = [user] + [u for u in users if u != user]
        for owner in order:
            fid = f"{owner}_{file_name}"
            if fid in perms and self._replicas_of(owner, fid):
                return owner, fid
        raise FSError("File not found.")

    @staticmethod
    def _owner_of(fid, users):
        best = None
        for name in users:
            if fid.startswith(name + "_") and (best is None or len(name) > len(best)):
                best = name
        return best

    @contextmanager
    def _file_lock(self, fid, user):
        resource = f"file_{fid}"
        owner = f"{user}@pid-{os.getpid()}"
        if not acquire_lock(resource, owner, self.operation_timeout, wait=0):
            raise FSError("File is being written by another process, please retry later.")
        try:
            yield
        finally:
            release_lock(resource, owner)

    # ------------------------------------------------------------------
    # Storage server helpers (two replicas: servers/server1 and servers/server2)
    # ------------------------------------------------------------------
    @staticmethod
    def _healthy(server):
        path = os.path.join(SERVERS_DIR, server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK | os.X_OK)

    @staticmethod
    def _replica_path(server, owner, fid):
        return os.path.join(SERVERS_DIR, server, owner, fid)

    def _replicas_of(self, owner, fid):
        return [srv for srv in STORAGE_SERVERS if os.path.isfile(self._replica_path(srv, owner, fid))]

    def _write_replica(self, server, owner, fid, content):
        os.makedirs(os.path.join(SERVERS_DIR, server, owner), exist_ok=True)
        write_text_atomic(self._replica_path(server, owner, fid), content)

    def _store_content(self, owner, fid, content):
        """Synchronously write the content to every healthy replica server."""
        written = []
        for srv in STORAGE_SERVERS:
            if self._healthy(srv):
                self._write_replica(srv, owner, fid, content)
                written.append(srv)
        if not written:
            raise FSError("No storage server is available.")
        if len(written) < len(STORAGE_SERVERS):
            log_operation(owner, "DEGRADED_WRITE", fid, "WARNING", f"written to {','.join(written)} only")
        return written

    def _load_content(self, owner, fid):
        """Read from the first healthy replica and recover any missing replica on healthy servers."""
        available = {}
        for srv in STORAGE_SERVERS:
            if not self._healthy(srv):
                continue
            path = self._replica_path(srv, owner, fid)
            if os.path.isfile(path):
                try:
                    available[srv] = read_text(path)
                except (OSError, UnicodeDecodeError):
                    continue
        if not available:
            raise FSError("File data unavailable: no healthy replica found.")
        content = next(iter(available.values()))
        for srv in STORAGE_SERVERS:
            if srv not in available and self._healthy(srv):
                self._write_replica(srv, owner, fid, content)
                log_operation(owner, "RECOVER_REPLICA", fid, "SUCCESS", f"restored on {srv}")
        return content

    def _check_one(self, owner, fid):
        states = {}
        contents = {}
        for srv in STORAGE_SERVERS:
            path = self._replica_path(srv, owner, fid)
            if not self._healthy(srv):
                states[srv] = "UNAVAILABLE"
            elif not os.path.isfile(path):
                states[srv] = "MISSING"
            else:
                try:
                    contents[srv] = read_text(path)
                    states[srv] = "OK"
                except (OSError, UnicodeDecodeError):
                    states[srv] = "CORRUPT"
        repaired = False
        if not contents:
            status = "LOST"
        elif len({sha256_text(text) for text in contents.values()}) > 1:
            status = "INCONSISTENT"
        else:
            good = next(iter(contents.values()))
            for srv in STORAGE_SERVERS:
                if states[srv] in ("MISSING", "CORRUPT"):
                    self._write_replica(srv, owner, fid, good)
                    states[srv] = "REPAIRED"
                    repaired = True
            all_ok = all(state in ("OK", "REPAIRED") for state in states.values())
            status = "CONSISTENT" if all_ok else "DEGRADED"
        return {"file_id": fid, "status": status, "replicas": states, "repaired": repaired}

    def _describe(self, owner, fid, level, servers):
        size = os.path.getsize(self._replica_path(servers[0], owner, fid)) if servers else 0
        return {
            "file_id": fid,
            "name": fid[len(owner) + 1:],
            "owner": owner,
            "permission": level,
            "servers": servers,
            "size": size,
        }
