"""Proxy server: sessions, access control, replication and file operations."""

import os
import time
import uuid
from contextlib import contextmanager

from distributed_fs import access, layout, locks, oplog
from distributed_fs.storage import StorageServer


class ProxyError(Exception):
    """Failed operation; the message is shown to the user."""


BUSY_MESSAGE = "File is being written by another process. Please retry later."
SYSTEM_BUSY_MESSAGE = "System is busy. Please retry later."
NOT_LOGGED_IN = "Not logged in. Use: login <username> <password>"
LOCK_WAIT_SECONDS = 1.0
INDEX_LOCK_WAIT_SECONDS = 5.0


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
    def __init__(self):
        layout.ensure_layout()
        self.system_config = self._load_system_config()
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.servers = [
            StorageServer(name, os.path.join(layout.SERVERS_DIR, name))
            for name in self.system_config["storage_servers"]
        ]

    # ------------------------------------------------------------------
    # Configuration, users, locking helpers
    # ------------------------------------------------------------------
    def _load_system_config(self):
        config = dict(layout.DEFAULT_SYSTEM_CONFIG)
        stored = layout.read_json(layout.SYSTEM_CONFIG_FILE, {})
        if isinstance(stored, dict):
            config.update(stored)
        config["storage_servers"] = [str(name) for name in config["storage_servers"]]
        for key in ("max_clients", "cache_size", "operation_timeout", "max_file_size"):
            config[key] = int(config[key])
        return config

    def _load_users(self):
        data = layout.read_json(layout.USERS_FILE, {})
        users = {}
        if isinstance(data, dict):
            for item in data.get("users", []):
                if isinstance(item, dict) and "username" in item:
                    users[str(item["username"])] = str(item.get("password", ""))
        return users

    def config_info(self):
        return {
            "storage_server_count": len(self.servers),
            "max_clients": self.max_clients,
            "cache_capacity": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.operation_timeout),
        }

    @contextmanager
    def _locked(self, resource, busy_message, wait=LOCK_WAIT_SECONDS):
        if not locks.acquire(resource, self.operation_timeout, wait=wait):
            raise ProxyError(busy_message)
        try:
            yield
        finally:
            locks.release(resource)

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def _load_sessions(self):
        data = layout.read_json(layout.SESSION_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_sessions(self, sessions):
        layout.write_json(layout.SESSION_FILE, sessions)

    @staticmethod
    def _prune_sessions(sessions):
        for session_id in list(sessions):
            record = sessions[session_id]
            if not isinstance(record, dict) or record.get("login_status") != "online" \
                    or not _pid_alive(record.get("pid")):
                del sessions[session_id]
        return sessions

    def _get_session(self, session_id):
        record = self._load_sessions().get(session_id) if session_id else None
        if not isinstance(record, dict) or record.get("login_status") != "online":
            raise ProxyError(NOT_LOGGED_IN)
        return record

    def login(self, client_id, username, password):
        with self._queued_for(client_id, username or "-", "LOGIN", "-"):
            users = self._load_users()
            if username not in users:
                oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED")
                raise ProxyError("User does not exist.")
            if users[username] != password:
                oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED")
                raise ProxyError("Incorrect password.")
            with self._locked("sessions", SYSTEM_BUSY_MESSAGE, wait=INDEX_LOCK_WAIT_SECONDS):
                sessions = self._prune_sessions(self._load_sessions())
                for record in sessions.values():
                    if record.get("client_id") == client_id:
                        raise ProxyError("This client is already logged in.")
                if len(sessions) >= self.max_clients:
                    raise ProxyError("Maximum number of clients reached.")
                session_id = uuid.uuid4().hex
                sessions[session_id] = {
                    "session_id": session_id,
                    "client_id": client_id,
                    "username": username,
                    "login_status": "online",
                    "login_time": layout.now_iso(),
                    "pid": os.getpid(),
                }
                self._save_sessions(sessions)
            oplog.log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
            return session_id

    def logout(self, session_id):
        record_session = self._load_sessions().get(session_id) or {}
        client_id = record_session.get("client_id", "-")
        username = record_session.get("username", "-")
        with self._queued_for(client_id, username, "LOGOUT", "-"):
            with self._locked("sessions", SYSTEM_BUSY_MESSAGE, wait=INDEX_LOCK_WAIT_SECONDS):
                sessions = self._load_sessions()
                record = sessions.pop(session_id, None)
                if record is None:
                    raise ProxyError(NOT_LOGGED_IN)
                self._save_sessions(sessions)
            oplog.log_operation(record.get("username"), "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------------
    # Operation queue (temp/): one JSON file per request
    # ------------------------------------------------------------------
    def _enqueue(self, client_id, username, operation, target):
        os.makedirs(layout.QUEUE_DIR, exist_ok=True)
        request_id = uuid.uuid4().hex
        now = layout.now_iso()
        record = {
            "request_id": request_id,
            "client_id": client_id,
            "username": username,
            "request_timestamp": now,
            "timestamp": now,
            "operation_type": operation,
            "target_file": target,
            "status": "PENDING",
            "status_code": None,
            "message": "",
        }
        path = os.path.join(
            layout.QUEUE_DIR,
            f"queue_{time.time_ns()}_{client_id}_{operation}_{request_id[:8]}.json",
        )
        try:
            layout.write_json(path, record)
        except OSError:
            pass
        return path, record

    @staticmethod
    def _finish(path, record, status_code, message):
        record["status"] = "COMPLETED" if status_code == 0 else "FAILED"
        record["status_code"] = status_code
        record["message"] = message
        try:
            layout.write_json(path, record)
        except OSError:
            pass

    @contextmanager
    def _queued_for(self, client_id, username, operation, target):
        path, record = self._enqueue(client_id, username, operation, target)
        try:
            yield
        except ProxyError as exc:
            self._finish(path, record, 1, str(exc))
            raise
        except Exception as exc:
            self._finish(path, record, 2, str(exc))
            raise
        else:
            self._finish(path, record, 0, "OK")

    def _queued(self, session, operation, target):
        return self._queued_for(session.get("client_id"), session.get("username"),
                                operation, target)

    # ------------------------------------------------------------------
    # File index (config/access.json) and replica helpers
    # ------------------------------------------------------------------
    def _load_index(self):
        data = layout.read_json(layout.ACCESS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _update_index(self, mutate):
        with self._locked("access_index", SYSTEM_BUSY_MESSAGE, wait=INDEX_LOCK_WAIT_SECONDS):
            index = self._load_index()
            mutate(index)
            layout.write_json(layout.ACCESS_FILE, index)

    def _exists(self, owner, file_id):
        return any(server.exists(owner, file_id) for server in self.servers)

    def _resolve(self, index, user, file_name):
        """Own file first, otherwise another user's file of that name."""
        own_id = f"{user}_{file_name}"
        candidates = []
        if own_id in index:
            candidates.append(own_id)
        for fid in sorted(index):
            meta = index[fid]
            if fid != own_id and isinstance(meta, dict) and meta.get("file_name") == file_name:
                candidates.append(fid)
        for fid in candidates:
            meta = index[fid]
            if self._exists(meta.get("owner", ""), fid):
                return fid
        return None

    def _find(self, user, file_name):
        index = self._load_index()
        fid = self._resolve(index, user, file_name)
        if fid is None:
            return index, None, None
        return index, fid, index[fid]

    def _verify(self, user, operation, fid, meta, log_name):
        level = meta.get("permission", "private")
        owner = meta.get("owner", "")
        allowed = access.is_allowed(operation, user, owner, level)
        oplog.log_operation(user, log_name, fid, "VERIFIED" if allowed else "DENIED",
                            level, "ALLOWED" if allowed else "DENIED")
        return allowed

    @staticmethod
    def _validate_name(file_name):
        if not file_name or file_name in (".", "..") or "/" in file_name \
                or "\\" in file_name or os.sep in file_name:
            raise ProxyError("Invalid file name.")

    def _write_replicas(self, owner, file_id, data):
        written = [server.server_id for server in self.servers if server.write_bytes(owner, file_id, data)]
        if not written:
            raise ProxyError("No storage server is available.")
        return written

    def _reconcile(self, owner, file_id, meta, repair=True):
        """Compare replicas with the recorded checksum and optionally repair them.

        Returns (data or None, {server_id: state}).
        """
        expected = meta.get("checksum")
        states = {server.server_id: server.state(owner, file_id, expected) for server in self.servers}
        good = [server for server in self.servers if states[server.server_id] == "OK"]
        if not good:
            return None, states
        data = good[0].read_bytes(owner, file_id)
        if data is None:
            return None, states
        if repair:
            for server in self.servers:
                if states[server.server_id] in ("MISSING", "CORRUPTED") and server.is_healthy():
                    if server.write_bytes(owner, file_id, data):
                        states[server.server_id] = "RECOVERED"
        return data, states

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._get_session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        level = str(permission).lower()
        if level not in access.PERMISSION_LEVELS:
            raise ProxyError("Invalid permission. Use one of: full, writable, readonly, private.")
        fid = f"{user}_{file_name}"
        with self._queued(session, "CREATE_FILE", fid):
            with self._locked(f"file_{fid}", BUSY_MESSAGE):
                if self._exists(user, fid):
                    raise ProxyError("File already exists.")
                now = layout.now_iso()
                self._write_replicas(user, fid, b"")
                entry = {
                    "owner": user,
                    "file_name": file_name,
                    "permission": level,
                    "size": 0,
                    "checksum": layout.sha256_hex(b""),
                    "created": now,
                    "updated": now,
                }
                self._update_index(lambda idx: idx.__setitem__(fid, entry))
            oplog.log_operation(user, "CREATE_FILE", fid, "SUCCESS", level, "ALLOWED")

    def read_file(self, session_id, file_name):
        session = self._get_session(session_id)
        user = session["username"]
        with self._queued(session, "READ_FILE", file_name):
            _, fid, meta = self._find(user, file_name)
            if fid is None:
                oplog.log_operation(user, "READ_FILE", file_name, "NOT_FOUND")
                raise ProxyError("File not found.")
            if not self._verify(user, "read", fid, meta, "READ_FILE"):
                raise ProxyError("Permission denied.")
            owner = meta["owner"]
            data, states = self._reconcile(owner, fid, meta, repair=False)
            if data is None:
                raise ProxyError("File data is unavailable on all storage servers.")
            if any(state in ("MISSING", "CORRUPTED") for state in states.values()):
                try:
                    with self._locked(f"file_{fid}", BUSY_MESSAGE):
                        data, states = self._reconcile(owner, fid, meta)
                except ProxyError:
                    pass
                if "RECOVERED" in states.values():
                    oplog.log_operation(user, "RECOVER_REPLICA", fid, "RECOVERED",
                                        meta.get("permission"), "ALLOWED")
            oplog.log_operation(user, "READ_FILE", fid, "SUCCESS", meta.get("permission"), "ALLOWED")
            return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._get_session(session_id)
        user = session["username"]
        data = str(content).encode("utf-8")
        if len(data) > self.max_file_size:
            raise ProxyError(f"File exceeds the {self.max_file_size // 1024}KB size limit.")
        with self._queued(session, "WRITE_FILE", file_name):
            _, fid, meta = self._find(user, file_name)
            if fid is None:
                oplog.log_operation(user, "WRITE_FILE", file_name, "NOT_FOUND")
                raise ProxyError("File not found.")
            if not self._verify(user, "write", fid, meta, "WRITE_FILE"):
                raise ProxyError("Permission denied.")
            owner = meta["owner"]
            with self._locked(f"file_{fid}", BUSY_MESSAGE):
                written = self._write_replicas(owner, fid, data)
                updated = dict(meta, size=len(data), checksum=layout.sha256_hex(data),
                               updated=layout.now_iso())
                self._update_index(lambda idx: idx.__setitem__(fid, updated))
            result = "SUCCESS" if len(written) >= 2 else "DEGRADED"
            oplog.log_operation(user, "WRITE_FILE", fid, result, meta.get("permission"), "ALLOWED")

    def delete_file(self, session_id, file_name):
        session = self._get_session(session_id)
        user = session["username"]
        with self._queued(session, "DELETE_FILE", file_name):
            _, fid, meta = self._find(user, file_name)
            if fid is None:
                oplog.log_operation(user, "DELETE_FILE", file_name, "NOT_FOUND")
                raise ProxyError("File not found.")
            if not self._verify(user, "delete", fid, meta, "DELETE_FILE"):
                raise ProxyError("Permission denied.")
            owner = meta["owner"]
            with self._locked(f"file_{fid}", BUSY_MESSAGE):
                for server in self.servers:
                    server.delete(owner, fid)
                self._update_index(lambda idx: idx.pop(fid, None))
            oplog.log_operation(user, "DELETE_FILE", fid, "SUCCESS", meta.get("permission"), "ALLOWED")

    def search_files(self, session_id, keyword):
        session = self._get_session(session_id)
        user = session["username"]
        with self._queued(session, "SEARCH_FILES", keyword):
            index = self._load_index()
            needle = str(keyword).lower()
            results = []
            for fid in sorted(index):
                meta = index[fid]
                if not isinstance(meta, dict):
                    continue
                name = str(meta.get("file_name", ""))
                if needle not in name.lower():
                    continue
                owner = meta.get("owner", "")
                locations = [server.server_id for server in self.servers if server.exists(owner, fid)]
                if not locations:
                    continue
                level = meta.get("permission", "private")
                results.append({
                    "file_id": fid,
                    "file_name": name,
                    "owner": owner,
                    "permission": level,
                    "locations": locations,
                    "readable": access.is_allowed("read", user, owner, level),
                })
            oplog.log_operation(user, "SEARCH_FILES", keyword, "SUCCESS")
            return results

    def list_files(self, session_id, owner=None):
        session = self._get_session(session_id)
        user = session["username"]
        target = owner or user
        with self._queued(session, "LIST_FILES", target):
            index = self._load_index()
            entries = []
            for fid in sorted(index):
                meta = index[fid]
                if not isinstance(meta, dict) or meta.get("owner") != target:
                    continue
                if not self._exists(target, fid):
                    continue
                states = {server.server_id: server.state(target, fid, meta.get("checksum"))
                          for server in self.servers}
                entries.append({
                    "file_id": fid,
                    "file_name": meta.get("file_name", ""),
                    "owner": target,
                    "permission": meta.get("permission", "private"),
                    "size": meta.get("size", 0),
                    "distribution": states,
                })
            oplog.log_operation(user, "LIST_FILES", target, "SUCCESS")
            return entries

    def integrity_check(self, session_id):
        session = self._get_session(session_id)
        user = session["username"]
        with self._queued(session, "INTEGRITY_CHECK", "*"):
            index = self._load_index()
            report = []
            for fid in sorted(index):
                meta = index[fid]
                if not isinstance(meta, dict):
                    continue
                owner = meta.get("owner", "")
                if not self._exists(owner, fid):
                    continue
                try:
                    with self._locked(f"file_{fid}", BUSY_MESSAGE):
                        _, states = self._reconcile(owner, fid, meta)
                except ProxyError as exc:
                    report.append({"file_id": fid, "replicas": {}, "consistent": False,
                                   "note": str(exc)})
                    continue
                consistent = all(state in ("OK", "RECOVERED") for state in states.values())
                report.append({"file_id": fid, "replicas": states, "consistent": consistent,
                               "note": ""})
            oplog.log_operation(user, "INTEGRITY_CHECK", "*", "SUCCESS")
            return report

    def status(self):
        sessions = self._prune_sessions(self._load_sessions())
        clients = [
            {
                "client_id": record.get("client_id"),
                "username": record.get("username"),
                "login_status": record.get("login_status"),
                "login_time": record.get("login_time"),
            }
            for record in sorted(sessions.values(), key=lambda r: str(r.get("login_time", "")))
        ]
        servers = [
            {"name": server.server_id, "path": server.directory,
             "status": "ONLINE" if server.is_healthy() else "UNAVAILABLE"}
            for server in self.servers
        ]
        index = self._load_index()
        files = []
        for fid in sorted(index):
            meta = index[fid]
            if not isinstance(meta, dict):
                continue
            owner = meta.get("owner", "")
            locations = [server.server_id for server in self.servers if server.exists(owner, fid)]
            if locations:
                files.append({"file_id": fid, "owner": owner, "locations": locations})
        return {"clients": clients, "max_clients": self.max_clients,
                "servers": servers, "files": files}
