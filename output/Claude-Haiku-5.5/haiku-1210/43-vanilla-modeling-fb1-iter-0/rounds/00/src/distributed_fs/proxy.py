"""Proxy server: sessions, authentication, permissions, replication and file operations."""

import os
import shutil
import time
import uuid

from distributed_fs.common import (
    CLIENTS_DIR,
    DEFAULT_SYSTEM_CONFIG,
    DEFAULT_USERS,
    FILE_NAME_PATTERN,
    FSError,
    FileLock,
    INDEX_FILE,
    LOGS_DIR,
    PERMISSION_LEVELS,
    PERMISSION_RULES,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
    ensure_environment,
    log_operation,
    make_file_id,
    read_json,
    read_text,
    sha256_text,
    timestamp_str,
    write_json,
    write_text_atomic,
)

OPERATION_LOG_NAMES = {
    "read": "READ_FILE",
    "write": "WRITE_FILE",
    "delete": "DELETE_FILE",
}


class Proxy:
    """Coordinates client requests with the storage servers.

    State is shared between processes through JSON files in config/, servers/
    and temp/, protected by lock files.
    """

    def __init__(self):
        ensure_environment()
        config = dict(DEFAULT_SYSTEM_CONFIG)
        config.update(read_json(SYSTEM_CONFIG_FILE, {}))
        config["storage_servers"] = list(config["storage_servers"])
        config["max_clients"] = int(config["max_clients"])
        config["cache_size"] = int(config["cache_size"])
        config["operation_timeout"] = int(config["operation_timeout"])
        config["max_file_size"] = int(config["max_file_size"])
        config["storage_server_count"] = len(config["storage_servers"])
        self.system_config = config
        self.server_names = config["storage_servers"]
        self.max_clients = config["max_clients"]
        self.operation_timeout = config["operation_timeout"]
        self.max_file_size = config["max_file_size"]

    # ------------------------------------------------------------------ locks
    def _meta_lock(self):
        return FileLock("meta", timeout=self.operation_timeout, wait=10.0,
                        busy_message="System is busy, please retry later.")

    def _file_lock(self, fid):
        return FileLock(f"write_{fid}", timeout=self.operation_timeout, wait=0.0,
                        busy_message="File is being written by another process, please retry later.")

    # --------------------------------------------------------------- sessions
    def _load_sessions(self):
        return read_json(SESSIONS_FILE, {"sessions": {}})

    def _save_sessions(self, data):
        write_json(SESSIONS_FILE, data)

    def _get_session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        sess = self._load_sessions()["sessions"].get(session_id)
        if sess is None or sess.get("login_status") != "online":
            raise FSError("Please login first.")
        return sess

    def login(self, client_id, username, password):
        users = read_json(USERS_FILE, DEFAULT_USERS)
        with self._meta_lock():
            if username not in users:
                log_operation(username, "LOGIN_FAILED", None, None, "unknown user")
                raise FSError("Login failed: unknown user.")
            if users[username] != password:
                log_operation(username, "LOGIN_FAILED", None, None, "incorrect password")
                raise FSError("Login failed: incorrect password.")
            data = self._load_sessions()
            sessions = data["sessions"]
            for sess in sessions.values():
                if sess.get("login_status") == "online" and sess.get("client_id") == client_id:
                    raise FSError("This client is already logged in.")
            active = [s for s in sessions.values() if s.get("login_status") == "online"]
            if len(active) >= self.max_clients:
                log_operation(username, "LOGIN_FAILED", None, None, "maximum clients reached")
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": time.time(),
                "login_time_str": timestamp_str(),
            }
            self._save_sessions(data)
        log_operation(username, "LOGIN_SUCCESS", None, None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        with self._meta_lock():
            data = self._load_sessions()
            sess = data["sessions"].get(session_id)
            if sess is None or sess.get("login_status") != "online":
                return None
            sess["login_status"] = "offline"
            self._save_sessions(data)
        log_operation(sess["username"], "LOGOUT", None, None, "SUCCESS")
        return sess["username"]

    # ------------------------------------------------------------ metadata
    def _load_index(self):
        return read_json(INDEX_FILE, {})

    def _save_index(self, index):
        write_json(INDEX_FILE, index)

    def _load_permissions(self):
        return read_json(PERMISSIONS_FILE, {})

    def _save_permissions(self, perms):
        write_json(PERMISSIONS_FILE, perms)

    def _resolve_file(self, username, file_name, index):
        own = make_file_id(username, file_name)
        if own in index:
            return own
        for fid in sorted(index):
            if index[fid].get("file_name") == file_name:
                return fid
        return None

    def _queue_record(self, fid, client_id, operation, status):
        path = os.path.join(os.path.dirname(INDEX_FILE), "..", "temp", f"queue_{fid}.json")
        path = os.path.normpath(path)
        entries = read_json(path, [])
        entries.append({
            "client_id": client_id,
            "request_timestamp": time.time(),
            "request_time": timestamp_str(),
            "operation": operation,
            "status": status,
        })
        write_json(path, entries[-100:])

    # ---------------------------------------------------------- permissions
    @staticmethod
    def _is_granted(username, owner, level, operation):
        if username == owner:
            return True
        return operation in PERMISSION_RULES.get(level, set())

    def _require(self, username, fid, meta, operation, perms):
        level = perms.get(fid, "private")
        granted = self._is_granted(username, meta["owner"], level, operation)
        log_operation(username, "PERMISSION_CHECK", fid, level,
                      f"{operation} {'GRANTED' if granted else 'DENIED'}")
        if not granted:
            log_operation(username, OPERATION_LOG_NAMES[operation], fid, level, "DENIED")
            raise FSError("Permission denied.")

    # ------------------------------------------------------------- replicas
    def _server_online(self, server):
        path = os.path.join(SERVERS_DIR, server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def _replica_path(self, server, owner, fid):
        return os.path.join(SERVERS_DIR, server, owner, fid)

    def _replica_state(self, meta, server):
        if not self._server_online(server):
            return "offline"
        content = read_text(self._replica_path(server, meta["owner"], meta["file_id"]))
        if content is None:
            return "missing"
        if sha256_text(content) != meta["checksum"]:
            return "corrupted"
        return "ok"

    def _replica_states(self, meta):
        return {server: self._replica_state(meta, server) for server in self.server_names}

    def _best_content(self, meta):
        for server in self.server_names:
            path = self._replica_path(server, meta["owner"], meta["file_id"])
            content = read_text(path)
            if content is not None and sha256_text(content) == meta["checksum"]:
                return content
        return None

    def _write_replicas(self, meta, content):
        for server in self.server_names:
            path = self._replica_path(server, meta["owner"], meta["file_id"])
            try:
                write_text_atomic(path, content)
            except OSError as exc:
                raise FSError(f"Failed to write replica on {server}: {exc}")

    def _repair_replicas(self, meta, content):
        repaired = []
        for server in self.server_names:
            if self._replica_state(meta, server) != "ok":
                path = self._replica_path(server, meta["owner"], meta["file_id"])
                try:
                    write_text_atomic(path, content)
                    repaired.append(server)
                except OSError:
                    pass
        return repaired

    def _try_recover(self, fid):
        """Restore bad or missing replicas from a valid copy, unless the file is being written."""
        lock = self._file_lock(fid)
        if not lock.acquire():
            return []
        try:
            meta = self._load_index().get(fid)
            if meta is None:
                return []
            content = self._best_content(meta)
            if content is None:
                return []
            repaired = self._repair_replicas(meta, content)
            if repaired:
                log_operation("system", "RECOVER_REPLICA", fid, None,
                              f"restored on {','.join(repaired)}")
            return repaired
        finally:
            lock.release()

    # ------------------------------------------------------------ file ops
    @staticmethod
    def _validate_name(file_name):
        if not FILE_NAME_PATTERN.match(file_name or ""):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")

    def create_file(self, session_id, file_name, permission):
        sess = self._get_session(session_id)
        user = sess["username"]
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission level. Use full, writable, readonly or private.")
        fid = make_file_id(user, file_name)
        with self._meta_lock():
            index = self._load_index()
            if fid in index:
                raise FSError("File already exists.")
            meta = {
                "file_id": fid,
                "owner": user,
                "file_name": file_name,
                "size": 0,
                "checksum": sha256_text(""),
                "created_at": timestamp_str(),
            }
            self._write_replicas(meta, "")
            index[fid] = meta
            self._save_index(index)
            perms = self._load_permissions()
            perms[fid] = permission
            self._save_permissions(perms)
            self._queue_record(fid, sess["client_id"], "CREATE", "completed")
        log_operation(user, "CREATE_FILE", fid, permission, "SUCCESS")
        return fid

    def check_read_access(self, session_id, file_name):
        """Verify read permission for a file (used on cache hits)."""
        sess = self._get_session(session_id)
        index = self._load_index()
        fid = self._resolve_file(sess["username"], file_name, index)
        if fid is None:
            raise FSError("File not found.")
        self._require(sess["username"], fid, index[fid], "read", self._load_permissions())

    def read_file(self, session_id, file_name):
        sess = self._get_session(session_id)
        user = sess["username"]
        index = self._load_index()
        fid = self._resolve_file(user, file_name, index)
        if fid is None:
            raise FSError("File not found.")
        meta = index[fid]
        perms = self._load_permissions()
        self._require(user, fid, meta, "read", perms)
        content = self._best_content(meta)
        if content is None:
            log_operation(user, "READ_FILE", fid, perms.get(fid), "FAILED: no valid replica")
            raise FSError("No valid replica available for this file.")
        states = self._replica_states(meta)
        if any(state != "ok" for state in states.values()):
            self._try_recover(fid)
        log_operation(user, "READ_FILE", fid, perms.get(fid), "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        sess = self._get_session(session_id)
        user = sess["username"]
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        index = self._load_index()
        fid = self._resolve_file(user, file_name, index)
        if fid is None:
            raise FSError("File not found.")
        perms = self._load_permissions()
        self._require(user, fid, index[fid], "write", perms)
        with self._file_lock(fid):
            with self._meta_lock():
                index = self._load_index()
                meta = index.get(fid)
                if meta is None:
                    raise FSError("File not found.")
                self._write_replicas(meta, content)
                meta["size"] = size
                meta["checksum"] = sha256_text(content)
                meta["modified_at"] = timestamp_str()
                index[fid] = meta
                self._save_index(index)
                self._queue_record(fid, sess["client_id"], "WRITE", "completed")
        log_operation(user, "WRITE_FILE", fid, perms.get(fid), "SUCCESS")

    def delete_file(self, session_id, file_name):
        sess = self._get_session(session_id)
        user = sess["username"]
        index = self._load_index()
        fid = self._resolve_file(user, file_name, index)
        if fid is None:
            raise FSError("File not found.")
        perms = self._load_permissions()
        self._require(user, fid, index[fid], "delete", perms)
        with self._file_lock(fid):
            with self._meta_lock():
                index = self._load_index()
                meta = index.pop(fid, None)
                if meta is None:
                    raise FSError("File not found.")
                for server in self.server_names:
                    path = self._replica_path(server, meta["owner"], fid)
                    try:
                        os.remove(path)
                    except FileNotFoundError:
                        pass
                    except OSError as exc:
                        raise FSError(f"Failed to delete replica on {server}: {exc}")
                self._save_index(index)
                perms = self._load_permissions()
                level = perms.pop(fid, None)
                self._save_permissions(perms)
                self._queue_record(fid, sess["client_id"], "DELETE", "completed")
        log_operation(user, "DELETE_FILE", fid, level, "SUCCESS")

    def list_files(self, session_id, owner=None):
        sess = self._get_session(session_id)
        user = sess["username"]
        target = owner or user
        if target != user and target not in read_json(USERS_FILE, DEFAULT_USERS):
            raise FSError("User not found.")
        index = self._load_index()
        perms = self._load_permissions()
        results = []
        for fid in sorted(index):
            meta = index[fid]
            if meta["owner"] != target:
                continue
            results.append({
                "file_id": fid,
                "file_name": meta["file_name"],
                "owner": target,
                "permission": perms.get(fid, "private"),
                "size": meta["size"],
                "replicas": self._replica_states(meta),
            })
        log_operation(user, "LIST_FILES", target, None, f"{len(results)} files")
        return results

    def search(self, session_id, keyword):
        sess = self._get_session(session_id)
        user = sess["username"]
        needle = keyword.lower()
        index = self._load_index()
        perms = self._load_permissions()
        storage = []
        for server in self.server_names:
            root = os.path.join(SERVERS_DIR, server)
            if not os.path.isdir(root):
                continue
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for fn in sorted(os.listdir(owner_dir)):
                    if fn.endswith(".tmp") or fn not in index:
                        continue
                    meta = index[fn]
                    if needle not in meta["file_name"].lower():
                        continue
                    level = perms.get(fn, "private")
                    if not self._is_granted(user, meta["owner"], level, "read"):
                        continue
                    storage.append({
                        "server": server,
                        "file_id": fn,
                        "file_name": meta["file_name"],
                        "owner": meta["owner"],
                    })
        log_operation(user, "SEARCH", keyword, None, f"{len(storage)} storage matches")
        return storage

    def integrity_check(self, session_id):
        sess = self._get_session(session_id)
        user = sess["username"]
        index = self._load_index()
        reports = []
        for fid in sorted(index):
            meta = index[fid]
            states = self._replica_states(meta)
            if all(state == "ok" for state in states.values()):
                status = "CONSISTENT"
            else:
                self._try_recover(fid)
                meta = self._load_index().get(fid, meta)
                states = self._replica_states(meta)
                if all(state == "ok" for state in states.values()):
                    status = "REPAIRED"
                elif self._best_content(meta) is None:
                    status = "UNRECOVERABLE"
                else:
                    status = "INCONSISTENT"
            reports.append({
                "file_id": fid,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "replicas": states,
                "consistency": status,
                "checked_at": timestamp_str(),
            })
        log_operation(user, "INTEGRITY_CHECK", None, None, f"{len(reports)} files checked")
        return reports

    # --------------------------------------------------------- system ops
    def status(self):
        sessions = self._load_sessions()["sessions"]
        active = [
            {"session_id": sid, "username": s["username"], "client_id": s["client_id"],
             "login_time": s.get("login_time_str", "")}
            for sid, s in sorted(sessions.items(), key=lambda kv: kv[1].get("login_time", 0))
            if s.get("login_status") == "online"
        ]
        servers = {s: ("online" if self._server_online(s) else "offline") for s in self.server_names}
        distribution = {}
        for server in self.server_names:
            count = 0
            for _dirpath, _dirs, files in os.walk(os.path.join(SERVERS_DIR, server)):
                count += sum(1 for f in files if not f.endswith(".tmp"))
            distribution[server] = count
        return {
            "active_sessions": active,
            "max_clients": self.max_clients,
            "servers": servers,
            "distribution": distribution,
            "total_files": len(self._load_index()),
        }

    def initialize(self):
        ensure_environment()

    def cleanup_system(self):
        with self._meta_lock():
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
            ensure_environment()
