"""Proxy server: sessions, permissions, replication, recovery and system management."""

import os
import shutil
import time
import uuid
from contextlib import contextmanager

from distributed_fs.common import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    SESSIONS_FILE,
    ensure_base_dirs,
    ensure_config_files,
    load_system_config,
    load_users,
    now_iso,
    read_json,
    validate_file_name,
    write_json,
)
from distributed_fs.errors import (
    AuthenticationError,
    FileBusy,
    FileNotFound,
    FSError,
    PermissionDenied,
    SessionError,
)
from distributed_fs.locking import LockManager
from distributed_fs.opqueue import OperationQueue
from distributed_fs.oplog import log_operation, log_permission_check
from distributed_fs.permissions import PermissionStore, is_allowed, validate_level
from distributed_fs.storage import MetadataStore, ReplicaStore, checksum, file_id

METADATA_WAIT = 10.0
METADATA_BUSY = "System is busy. Please retry later."
FILE_BUSY = "File is being written by another process. Please retry later."


def _pid_alive(pid):
    """Best-effort check whether a process is still running."""
    if not isinstance(pid, int):
        return False
    if pid == os.getpid() or os.name == "nt":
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


def _format_details(details):
    return " ".join(f"{key}={value}" for key, value in details.items())


class Proxy:
    """Coordinates clients, storage servers, metadata and permissions."""

    def __init__(self):
        ensure_base_dirs()
        ensure_config_files()
        self.system_config = load_system_config()
        ensure_base_dirs(self.system_config["storage_servers"])
        self.servers = list(self.system_config["storage_servers"])
        self.permissions = PermissionStore()
        self.metadata = MetadataStore()
        self.replicas = ReplicaStore(self.servers)
        self.locks = LockManager(timeout=self.system_config["operation_timeout"])
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ sessions

    def _read_sessions(self):
        data = read_json(SESSIONS_FILE, {})
        sessions = data.get("sessions") if isinstance(data, dict) else None
        return sessions if isinstance(sessions, dict) else {}

    def _write_sessions(self, sessions):
        write_json(SESSIONS_FILE, {"sessions": sessions})

    def _session(self, session_id):
        if not session_id:
            raise SessionError()
        info = self._read_sessions().get(session_id)
        if not isinstance(info, dict) or info.get("login_status") != "online":
            raise SessionError()
        return info

    def login(self, username, password, client_id):
        """Authenticate a user and register an online session. Returns the session id."""
        users = load_users()
        if not username or users.get(username) != password:
            log_operation(username, client_id, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise AuthenticationError()
        session_id = uuid.uuid4().hex
        try:
            with self.locks.hold("sessions", wait=METADATA_WAIT, busy_message=METADATA_BUSY):
                sessions = {}
                for sid, info in self._read_sessions().items():
                    if (
                        isinstance(info, dict)
                        and info.get("login_status") == "online"
                        and _pid_alive(info.get("pid"))
                    ):
                        sessions[sid] = info
                if len(sessions) >= int(self.system_config["max_clients"]):
                    raise FSError("Maximum number of clients reached.")
                sessions[session_id] = {
                    "client_id": client_id,
                    "username": username,
                    "pid": os.getpid(),
                    "login_status": "online",
                    "login_time": now_iso(),
                }
                self._write_sessions(sessions)
        except FSError as err:
            log_operation(username, client_id, "LOGIN_FAILED", "-", "FAILED", err.message)
            raise
        log_operation(username, client_id, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id, client_id=None):
        """Mark the session offline and log the logout."""
        with self.locks.hold("sessions", wait=METADATA_WAIT, busy_message=METADATA_BUSY):
            sessions = self._read_sessions()
            info = sessions.get(session_id)
            if not isinstance(info, dict) or info.get("login_status") != "online":
                raise SessionError()
            info["login_status"] = "offline"
            info["logout_time"] = now_iso()
            self._write_sessions(sessions)
        log_operation(info.get("username"), info.get("client_id") or client_id, "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------------ helpers

    @contextmanager
    def _operation(self, info, operation, target):
        """Record the queue entry and audit the outcome of one operation."""
        user = info["username"]
        client = info.get("client_id")
        details = {}
        self.queue.record(client, operation, target)
        try:
            yield details
        except Exception as err:
            message = err.message if isinstance(err, FSError) else (str(err) or err.__class__.__name__)
            log_operation(user, client, operation, target, "FAILED", message)
            raise
        log_operation(user, client, operation, target, "SUCCESS", _format_details(details))

    @staticmethod
    def _file_resource(fid):
        return f"file:{fid}"

    def _resolve(self, user, file_name):
        """Find the user's own file, or else another user's file with the same name."""
        files = self.metadata.load()["files"]
        own = file_id(user, file_name)
        if own in files:
            return own, files[own]
        matches = sorted(fid for fid, meta in files.items() if meta.get("file_name") == file_name)
        if matches:
            return matches[0], files[matches[0]]
        raise FileNotFound()

    def _check(self, info, fid, meta, file_name, action):
        level = self.permissions.get_level(fid) or "private"
        allowed = is_allowed(info["username"], meta["owner"], level, action)
        log_permission_check(info["username"], info.get("client_id"), action.upper(), file_name, level, allowed)
        if not allowed:
            raise PermissionDenied()

    def _inspect(self, fid, meta):
        """Check every replica. Returns (states, contents-of-healthy-replicas)."""
        states, contents = {}, {}
        for server in self.servers:
            if not self.replicas.is_online(server):
                states[server] = "offline"
                continue
            content = self.replicas.read(server, meta["owner"], fid)
            if content is None:
                states[server] = "missing"
            elif checksum(content) != meta.get("checksum"):
                states[server] = "corrupted"
            else:
                states[server] = "ok"
                contents[server] = content
        return states, contents

    def _sync_replicas(self, fid):
        """Repair missing/corrupted replicas from a good copy and update consistency flags."""
        with self.locks.hold("metadata", METADATA_WAIT, METADATA_BUSY):
            data = self.metadata.load()
            meta = data["files"].get(fid)
            if meta is None:
                return {}, []
            states, contents = self._inspect(fid, meta)
            repaired = []
            if contents:
                good = next(iter(contents.values()))
                for server in self.servers:
                    if states.get(server) in ("missing", "corrupted") and self.replicas.is_online(server):
                        try:
                            self.replicas.write(server, meta["owner"], fid, good)
                        except OSError:
                            continue
                        states[server] = "ok"
                        repaired.append(server)
            changed = bool(repaired)
            now = now_iso()
            replicas = meta.setdefault("replicas", {})
            for server in self.servers:
                consistent = states[server] == "ok"
                rep = replicas.setdefault(server, {"consistent": False, "last_synced_at": None})
                if rep.get("consistent") != consistent:
                    rep["consistent"] = consistent
                    changed = True
                if server in repaired:
                    rep["last_synced_at"] = now
            if changed:
                self.metadata.save(data)
            return states, repaired

    def _sync_if_idle(self, fid):
        """Run replica recovery only when no other process is writing the file."""
        resource = self._file_resource(fid)
        token = self.locks.acquire(resource, 0)
        if token is None:
            return None
        try:
            return self._sync_replicas(fid)
        except FileBusy:
            return None
        finally:
            self.locks.release(resource, token)

    def _read_verified(self, fid):
        for _ in range(3):
            meta = self.metadata.load()["files"].get(fid)
            if meta is None:
                raise FileNotFound()
            for server in self.replicas.online_servers():
                content = self.replicas.read(server, meta["owner"], fid)
                if content is not None and checksum(content) == meta.get("checksum"):
                    return content
            time.sleep(0.05)
        raise FSError("No healthy replica is available for this file.")

    # ------------------------------------------------------------------ file operations

    def create_file(self, session_id, file_name, permission="private"):
        info = self._session(session_id)
        with self._operation(info, "CREATE_FILE", file_name) as details:
            validate_file_name(file_name)
            validate_level(permission)
            owner = info["username"]
            fid = file_id(owner, file_name)
            details["permission"] = permission
            with self.locks.hold("metadata", METADATA_WAIT, METADATA_BUSY):
                data = self.metadata.load()
                if fid in data["files"]:
                    raise FSError("File already exists.")
                online = self.replicas.online_servers()
                if not online:
                    raise FSError("No storage server is available.")
                now = now_iso()
                replicas = {}
                for server in self.servers:
                    replicas[server] = {"consistent": False, "last_synced_at": None}
                    if server in online:
                        try:
                            self.replicas.write(server, owner, fid, "")
                        except OSError:
                            continue
                        replicas[server] = {"consistent": True, "last_synced_at": now}
                if not any(rep["consistent"] for rep in replicas.values()):
                    raise FSError("Could not create replicas on any storage server.")
                data["files"][fid] = {
                    "fid": fid,
                    "file_name": file_name,
                    "owner": owner,
                    "created_at": now,
                    "updated_at": now,
                    "size": 0,
                    "checksum": checksum(""),
                    "replicas": replicas,
                }
                self.metadata.save(data)
                self.permissions.set_level(fid, permission)

    def read_file(self, session_id, file_name):
        info = self._session(session_id)
        with self._operation(info, "READ_FILE", file_name) as details:
            fid, meta = self._resolve(info["username"], file_name)
            self._check(info, fid, meta, file_name, "read")
            details["owner"] = meta["owner"]
            synced = self._sync_if_idle(fid)
            if synced is not None and synced[1]:
                details["repaired"] = ",".join(synced[1])
            content = self._read_verified(fid)
            details["source"] = "storage_server"
            return content

    def write_file(self, session_id, file_name, content):
        info = self._session(session_id)
        with self._operation(info, "WRITE_FILE", file_name) as details:
            if not isinstance(content, str):
                raise FSError("File content must be text.")
            size = len(content.encode("utf-8"))
            max_size = int(self.system_config["max_file_size"])
            if size > max_size:
                raise FSError(f"File exceeds the maximum size of {max_size // 1024}KB.")
            fid, meta = self._resolve(info["username"], file_name)
            self._check(info, fid, meta, file_name, "write")
            digest = checksum(content)
            with self.locks.hold(self._file_resource(fid), 0, FILE_BUSY):
                with self.locks.hold("metadata", METADATA_WAIT, METADATA_BUSY):
                    data = self.metadata.load()
                    current = data["files"].get(fid)
                    if current is None:
                        raise FileNotFound()
                    online = self.replicas.online_servers()
                    if not online:
                        raise FSError("No storage server is available.")
                    now = now_iso()
                    written = 0
                    replicas = current.setdefault("replicas", {})
                    for server in self.servers:
                        rep = replicas.setdefault(server, {})
                        if server not in online:
                            rep["consistent"] = False
                            continue
                        try:
                            self.replicas.write(server, current["owner"], fid, content)
                        except OSError:
                            rep["consistent"] = False
                            continue
                        rep["consistent"] = True
                        rep["last_synced_at"] = now
                        written += 1
                    if written == 0:
                        raise FSError("Write failed: no storage server accepted the data.")
                    current.update(size=size, checksum=digest, updated_at=now)
                    self.metadata.save(data)
            details["size"] = size
            details["replicas_written"] = written

    def delete_file(self, session_id, file_name):
        info = self._session(session_id)
        with self._operation(info, "DELETE_FILE", file_name):
            fid, meta = self._resolve(info["username"], file_name)
            self._check(info, fid, meta, file_name, "delete")
            with self.locks.hold(self._file_resource(fid), 0, FILE_BUSY):
                with self.locks.hold("metadata", METADATA_WAIT, METADATA_BUSY):
                    data = self.metadata.load()
                    removed = data["files"].pop(fid, None)
                    if removed is None:
                        raise FileNotFound()
                    for server in self.servers:
                        if self.replicas.is_online(server):
                            self.replicas.remove(server, removed["owner"], fid)
                    self.metadata.save(data)
                    self.permissions.remove(fid)

    def search_files(self, session_id, keyword):
        info = self._session(session_id)
        with self._operation(info, "SEARCH_FILES", keyword) as details:
            if not keyword:
                raise FSError("Search keyword must not be empty.")
            locations = {}
            for server in self.servers:
                if not self.replicas.is_online(server):
                    continue
                for fid in self.replicas.scan(server):
                    locations.setdefault(fid, []).append(server)
            results = []
            for fid, meta in sorted(self.metadata.load()["files"].items()):
                if keyword.lower() not in meta["file_name"].lower():
                    continue
                level = self.permissions.get_level(fid) or "private"
                if not is_allowed(info["username"], meta["owner"], level, "read"):
                    continue
                results.append(
                    {
                        "file_name": meta["file_name"],
                        "owner": meta["owner"],
                        "locations": sorted(locations.get(fid, [])),
                    }
                )
            details["matches"] = len(results)
            return results

    def list_files(self, session_id, username=None):
        info = self._session(session_id)
        target = username or info["username"]
        with self._operation(info, "LIST_FILES", target) as details:
            results = []
            for fid, meta in sorted(self.metadata.load()["files"].items()):
                if meta["owner"] != target:
                    continue
                level = self.permissions.get_level(fid) or "private"
                if not is_allowed(info["username"], meta["owner"], level, "read"):
                    continue
                replicas = {}
                for server in self.servers:
                    rep = meta.get("replicas", {}).get(server, {})
                    path = self.replicas.replica_path(server, meta["owner"], fid)
                    if not self.replicas.is_online(server):
                        replicas[server] = "offline"
                    elif not os.path.isfile(path):
                        replicas[server] = "missing"
                    elif rep.get("consistent"):
                        replicas[server] = "consistent"
                    else:
                        replicas[server] = "inconsistent"
                results.append(
                    {
                        "file_name": meta["file_name"],
                        "owner": meta["owner"],
                        "permission": level,
                        "size": meta.get("size", 0),
                        "replicas": replicas,
                    }
                )
            details["files"] = len(results)
            return results

    # ------------------------------------------------------------------ system operations

    def integrity_check(self, session_id):
        info = self._session(session_id)
        with self._operation(info, "INTEGRITY_CHECK", "all") as details:
            results = []
            for fid, meta in sorted(self.metadata.load()["files"].items()):
                synced = self._sync_if_idle(fid)
                if synced is None:
                    states, _ = self._inspect(fid, meta)
                    repaired = []
                else:
                    states, repaired = synced
                if not states:
                    continue
                if all(state == "ok" for state in states.values()):
                    status = "REPAIRED" if repaired else "CONSISTENT"
                elif all(state == "offline" for state in states.values()):
                    status = "UNAVAILABLE"
                elif not any(state == "ok" for state in states.values()):
                    status = "LOST"
                else:
                    status = "DEGRADED"
                results.append(
                    {
                        "file_name": meta["file_name"],
                        "owner": meta["owner"],
                        "replicas": states,
                        "repaired": repaired,
                        "status": status,
                    }
                )
            details["files"] = len(results)
            return results

    def status(self, session_id):
        info = self._session(session_id)
        with self._operation(info, "STATUS", "system") as details:
            active = []
            for session in self._read_sessions().values():
                if (
                    isinstance(session, dict)
                    and session.get("login_status") == "online"
                    and _pid_alive(session.get("pid"))
                ):
                    active.append(
                        {
                            "client_id": session.get("client_id"),
                            "username": session.get("username"),
                            "pid": session.get("pid"),
                        }
                    )
            servers = {server: ("online" if self.replicas.is_online(server) else "offline") for server in self.servers}
            files = []
            for fid, meta in sorted(self.metadata.load()["files"].items()):
                locations = [
                    server
                    for server in self.servers
                    if os.path.isfile(self.replicas.replica_path(server, meta["owner"], fid))
                ]
                files.append({"file_name": meta["file_name"], "owner": meta["owner"], "locations": locations})
            details["files"] = len(files)
            return {"active_clients": active, "storage_servers": servers, "files": files}

    def init_system(self):
        """Create the directory structure and default configuration files."""
        ensure_base_dirs(self.servers)
        ensure_config_files()
        log_operation("system", None, "INIT_SYSTEM", "-", "SUCCESS")

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/ contents) while keeping config/."""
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
        ensure_base_dirs(self.servers)
        log_operation("system", None, "CLEANUP", "-", "SUCCESS")
