"""Proxy server: sessions, permission checks, file operations, replication,
recovery, search, status and system management."""
import os
import re
import shutil
import time
from contextlib import contextmanager

from distributed_fs.config import load_system_config, load_users
from distributed_fs.errors import DFSError
from distributed_fs.file_lock import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.metadata import MetadataStore, make_file_id
from distributed_fs.op_queue import OperationQueue
from distributed_fs.paths import (CLIENTS_DIR, CONFIG_DIR, LOGS_DIR, SERVERS_DIR,
                                  TEMP_DIR, ensure_dirs, server_dir)
from distributed_fs.permissions import (DELETE, READ, WRITE, can_access,
                                        check_permission, normalize_permission)
from distributed_fs.session_store import SessionStore
from distributed_fs.storage import OK, ReplicaManager, sha256_hex


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _dir_size(path):
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


class Proxy:
    """Single entry point used by clients."""

    NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")

    def __init__(self):
        # Storage server directories are created on first start only when the
        # servers/ tree does not exist yet; removed servers stay offline.
        ensure_dirs(create_servers=not os.path.isdir(SERVERS_DIR))
        self.system_config = load_system_config()
        self.users = load_users()
        self.servers = [str(s) for s in self.system_config["storage_servers"]]
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.replica_count = int(self.system_config["replica_count"])
        self.lock_owner = f"proxy_{os.getpid()}"
        self.sessions = SessionStore(self.max_clients, self.timeout, self.lock_owner)
        self.metadata = MetadataStore(self.lock_owner, self.timeout)
        self.storage = ReplicaManager(self.servers)
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        if not session_id:
            raise DFSError("Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise DFSError("Session is invalid or expired. Please login again.")
        return session

    def _session_or_user(self, session_id):
        """Resolve a session ID; a known username is also accepted as identity."""
        session = self.sessions.get(session_id) if session_id else None
        if session is not None:
            return session
        if session_id and session_id in self.users:
            return {"session_id": None, "client_id": f"user_{session_id}",
                    "username": session_id}
        return self._session(session_id)

    @contextmanager
    def _track(self, session, operation, target):
        """Queue the operation in temp/, then log its outcome."""
        qpath = self.queue.enqueue(session["client_id"], operation, target)
        try:
            yield
        except Exception as exc:
            self.queue.complete(qpath, "FAILED", str(exc))
            log_operation(session["username"], operation, target, "FAILED", str(exc))
            raise
        self.queue.complete(qpath, "COMPLETED")
        log_operation(session["username"], operation, target, "SUCCESS")

    def _validate_name(self, name):
        if not name or name in (".", "..") or not self.NAME_PATTERN.match(name):
            raise DFSError("Invalid file name. Use letters, digits, '.', '_' or '-' "
                           "(max 100 characters).")
        return name

    def _find(self, user, file_name):
        fid, entry = self.metadata.resolve(user, file_name)
        if fid is None:
            raise DFSError("File not found.")
        return fid, entry

    def _authorize(self, user, file_name, entry, operation):
        if not check_permission(user, entry["owner"], file_name,
                                entry["permission"], operation):
            raise DFSError("Permission denied.")

    def _lock_file(self, file_id, owner):
        lock = FileLock(f"file_{file_id}", owner, self.timeout)
        if not lock.acquire(wait=0):
            raise DFSError("File is being written by another process, please retry later.")
        return lock

    def _set_replicas(self, file_id, replicas):
        def mutate(files):
            if file_id in files:
                files[file_id]["replicas"] = list(replicas)
        self.metadata.update(mutate)

    def _fetch(self, reader, file_name, file_id, entry):
        data, repaired, healthy = self.storage.recover(
            entry["owner"], file_id, entry["checksum"])
        if data is None:
            raise DFSError("No healthy replica is available for this file.")
        if repaired:
            log_operation(reader, "RECOVER", file_name, "SUCCESS",
                          f"file={file_id} restored_on={','.join(repaired)}")
        if sorted(healthy) != sorted(entry.get("replicas", [])):
            self._set_replicas(file_id, healthy)
        return data

    def _locate_physical(self, user, file_name):
        """Find a replica on disk for file_name when no metadata entry exists.

        Returns (owner, file_id) or None. The user's own directory is preferred.
        """
        for server in self.servers:
            base = server_dir(server)
            if not os.path.isdir(base):
                continue
            try:
                owners = [user] + sorted(os.listdir(base))
            except OSError:
                continue
            for owner in owners:
                file_id = make_file_id(owner, file_name)
                if os.path.isfile(self.storage.replica_path(server, owner, file_id)):
                    return owner, file_id
        return None

    def _read_unverified(self, owner, file_id):
        """Read any existing replica when no checksum is recorded."""
        for server in self.servers:
            path = self.storage.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    with open(path, "rb") as fh:
                        return fh.read()
                except OSError:
                    continue
        raise DFSError("No healthy replica is available for this file.")

    # ------------------------------------------------------------ system level
    def init_system(self):
        ensure_dirs(create_servers=True)
        load_system_config()
        load_users()

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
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
        ensure_dirs(create_servers=False)

    def status(self):
        sessions = self.sessions.list_active()
        servers = {}
        distribution = {}
        for server in self.servers:
            available = self.storage.server_available(server)
            servers[server] = "ONLINE" if available else "OFFLINE"
            count = 0
            if available:
                base = server_dir(server)
                for owner in os.listdir(base):
                    owner_dir = os.path.join(base, owner)
                    if os.path.isdir(owner_dir):
                        count += len([f for f in os.listdir(owner_dir)
                                      if os.path.isfile(os.path.join(owner_dir, f))])
            distribution[server] = count
        disk = sum(_dir_size(d) for d in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR,
                                          TEMP_DIR, CONFIG_DIR) if os.path.isdir(d))
        return {
            "active_clients": sessions,
            "servers": servers,
            "distribution": distribution,
            "total_files": len(self.metadata.all_files()),
            "disk_usage_bytes": disk,
        }

    def get_config(self):
        return dict(self.system_config)

    # ---------------------------------------------------------------- sessions
    def login(self, username, password, client_id):
        if username not in self.users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "unknown user")
            raise DFSError("Login failed: user does not exist.")
        if self.users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
            raise DFSError("Login failed: incorrect password.")
        session = self.sessions.create(username, client_id)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            return
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        name = self._validate_name(file_name)
        level = normalize_permission(permission)
        file_id = make_file_id(user, name)
        with self._track(session, "CREATE_FILE", name):
            lock = self._lock_file(file_id, user)
            try:
                if self.metadata.get(file_id) is not None:
                    raise DFSError("File already exists.")
                data = b""
                replicas = self.storage.write_replicas(user, file_id, data)
                stamp = _now()
                entry = {
                    "file_name": name,
                    "owner": user,
                    "permission": level,
                    "size": 0,
                    "checksum": sha256_hex(data),
                    "replicas": replicas,
                    "created_at": stamp,
                    "modified_at": stamp,
                }

                def mutate(files):
                    files[file_id] = entry
                self.metadata.update(mutate)
            finally:
                lock.release()

    def read_file(self, session_id, file_name):
        session = self._session_or_user(session_id)
        user = session["username"]
        with self._track(session, "READ_FILE", file_name):
            file_id, entry = self.metadata.resolve(user, file_name)
            if file_id is None:
                located = self._locate_physical(user, file_name)
                if located is None:
                    raise DFSError("File not found.")
                owner, file_id = located
                entry = {
                    "file_name": file_name,
                    "owner": owner,
                    "permission": "full",
                    "checksum": None,
                    "replicas": [],
                }
            self._authorize(user, file_name, entry, READ)
            if entry.get("checksum") is None:
                data = self._read_unverified(entry["owner"], file_id)
            else:
                data = self._fetch(user, file_name, file_id, entry)
            return data.decode("utf-8", errors="replace")

    def validate_cached_read(self, session_id, file_name):
        """Permission check for a cache hit; returns the current checksum."""
        session = self._session(session_id)
        user = session["username"]
        file_id, entry = self._find(user, file_name)
        self._authorize(user, file_name, entry, READ)
        return entry["checksum"]

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        data = content.encode("utf-8")
        with self._track(session, "WRITE_FILE", file_name):
            if len(data) > self.max_file_size:
                raise DFSError("File exceeds the maximum size of 500KB.")
            file_id, entry = self._find(user, file_name)
            self._authorize(user, file_name, entry, WRITE)
            lock = self._lock_file(file_id, user)
            try:
                replicas = self.storage.write_replicas(entry["owner"], file_id, data)
                if len(replicas) < self.replica_count:
                    log_operation(user, "REPLICA_DEGRADED", file_name, "WARNING",
                                  f"replicas={','.join(replicas)}")
                checksum = sha256_hex(data)
                size = len(data)

                def mutate(files):
                    current = files.get(file_id)
                    if current is None:
                        raise DFSError("File not found.")
                    current.update(size=size, checksum=checksum,
                                   replicas=list(replicas), modified_at=_now())
                self.metadata.update(mutate)
            finally:
                lock.release()

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        with self._track(session, "DELETE_FILE", file_name):
            file_id, entry = self._find(user, file_name)
            self._authorize(user, file_name, entry, DELETE)
            lock = self._lock_file(file_id, user)
            try:
                self.storage.remove_replicas(entry["owner"], file_id)

                def mutate(files):
                    files.pop(file_id, None)
                self.metadata.update(mutate)
            finally:
                lock.release()

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        if target not in self.users:
            raise DFSError(f"Unknown user: {target}")
        with self._track(session, "LIST_FILES", target):
            files = self.metadata.all_files()
            result = []
            for file_id in sorted(files):
                entry = files[file_id]
                if entry["owner"] != target:
                    continue
                if not can_access(user, entry["owner"], entry["permission"], READ):
                    continue
                result.append({
                    "file_name": entry["file_name"],
                    "owner": entry["owner"],
                    "permission": entry["permission"],
                    "size": entry.get("size", 0),
                    "replicas": self.storage.statuses(entry["owner"], file_id,
                                                      entry["checksum"]),
                })
            return result

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = keyword.lower()
        with self._track(session, "SEARCH", keyword):
            files = self.metadata.all_files()
            found = {}
            for server in self.servers:
                if not self.storage.server_available(server):
                    continue
                base = server_dir(server)
                try:
                    owners = os.listdir(base)
                except OSError:
                    continue
                for owner in owners:
                    owner_dir = os.path.join(base, owner)
                    if not os.path.isdir(owner_dir):
                        continue
                    try:
                        names = os.listdir(owner_dir)
                    except OSError:
                        continue
                    for file_id in names:
                        entry = files.get(file_id)
                        if entry is None or entry["owner"] != owner:
                            continue
                        if needle not in entry["file_name"].lower():
                            continue
                        if not can_access(user, entry["owner"], entry["permission"], READ):
                            continue
                        item = found.setdefault(file_id, {
                            "file_name": entry["file_name"],
                            "owner": entry["owner"],
                            "permission": entry["permission"],
                            "size": entry.get("size", 0),
                            "locations": [],
                        })
                        item["locations"].append(server)
            return [found[k] for k in sorted(found, key=lambda k: found[k]["file_name"])]

    def integrity_check(self, session_id):
        session = self._session(session_id)
        with self._track(session, "INTEGRITY_CHECK", "all"):
            files = self.metadata.all_files()
            lines = []
            issues = 0
            if not files:
                lines.append("No files to check.")
            for file_id in sorted(files):
                entry = files[file_id]
                owner = entry["owner"]
                checksum = entry["checksum"]
                statuses = self.storage.statuses(owner, file_id, checksum)
                recovered = []
                if any(v != OK for v in statuses.values()):
                    data, recovered, _healthy = self.storage.recover(owner, file_id, checksum)
                    if data is not None:
                        statuses = self.storage.statuses(owner, file_id, checksum)
                    if recovered:
                        log_operation(session["username"], "RECOVER", entry["file_name"],
                                      "SUCCESS", f"file={file_id} restored_on={','.join(recovered)}")
                consistent = all(v == OK for v in statuses.values())
                if not consistent:
                    issues += 1
                healthy = [s for s, v in statuses.items() if v == OK]
                if sorted(healthy) != sorted(entry.get("replicas", [])):
                    self._set_replicas(file_id, healthy)
                detail = ", ".join(f"{s}={v}" for s, v in statuses.items())
                state = "CONSISTENT" if consistent else "INCONSISTENT"
                extra = f" (recovered on {', '.join(recovered)})" if recovered else ""
                lines.append(f"{file_id}: {detail} -> {state}{extra}")
            lines.append(f"Integrity check finished: {len(files)} file(s), {issues} with issues.")
            return lines
