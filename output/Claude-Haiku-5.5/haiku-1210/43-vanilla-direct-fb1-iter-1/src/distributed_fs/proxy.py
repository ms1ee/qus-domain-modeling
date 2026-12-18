"""Proxy server: sessions, permission checks, replication, metadata and system management."""

import os
import re
import shutil
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.permissions import DELETE, READ, WRITE, check_access, is_allowed
from distributed_fs.sessions import SessionStore
from distributed_fs.settings import (
    CLIENTS_DIR,
    LOGS_DIR,
    PERMISSION_LEVELS,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_directories,
    load_json,
    load_system_config,
    load_users,
    save_json,
)
from distributed_fs.storage import FileIndex, ReplicaStore, make_file_id, sha256_text

_BAD_NAME_CHARS = re.compile(r'[\\/:*?"<>|\x00]')


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def validate_file_name(name):
    if (not name or name in (".", "..") or name != name.strip()
            or len(name) > 200 or _BAD_NAME_CHARS.search(name)):
        raise FSError("Invalid file name.")


class Proxy:
    def __init__(self):
        ensure_directories()
        self.system_config = load_system_config()
        self.servers = [str(s) for s in self.system_config["storage_servers"]]
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionStore(int(self.system_config["max_clients"]))
        self.index = FileIndex()
        self.replicas = ReplicaStore(self.servers)
        self.client_id = "client_%d" % os.getpid()

    # ------------------------------------------------------------------ helpers

    def _failed(self, user, operation, target, error):
        log_operation(user, operation, target, "FAILURE", str(error))

    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        record = self.sessions.get(session_id)
        if record is None:
            raise FSError("Session is no longer valid. Please login again.")
        return record

    def _resolve(self, username, file_name):
        """Own file first; otherwise another user's file with the same name."""
        files = self.index.all()
        own = make_file_id(username, file_name)
        if own in files:
            return own
        matches = sorted(fid for fid, meta in files.items() if meta.get("name") == file_name)
        if not matches:
            raise FSError("File not found.")
        return matches[0]

    def _meta(self, fid):
        meta = self.index.all().get(fid)
        if meta is None:
            raise FSError("File not found.")
        return meta

    def _lock_file(self, fid):
        lock = FileLock("file_" + fid)
        if not lock.try_acquire():
            raise FSError("File is being written by another process. Please retry later.")
        return lock

    def _enqueue(self, fid, client_id, username, operation):
        """Record the request in temp/queue_<file>.json (kept after completion)."""
        path = os.path.join(TEMP_DIR, "queue_%s.json" % fid)
        entries = load_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append({
            "client_id": client_id,
            "timestamp": round(time.time(), 3),
            "operation": operation,
            "user": username,
            "status": "COMPLETED",
        })
        save_json(path, entries[-100:])

    def _scan_storage(self):
        """Map file id -> list of storage servers holding a replica on disk."""
        found = {}
        for server in self.servers:
            root = ReplicaStore.server_root(server)
            if not os.path.isdir(root):
                continue
            for owner in os.listdir(root):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for entry in os.listdir(owner_dir):
                    if entry.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, entry)):
                        found.setdefault(entry, []).append(server)
        return found

    # ----------------------------------------------------------- sessions

    def login(self, username, password):
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username or "-", "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        session_id = uuid.uuid4().hex
        record = {
            "client_id": self.client_id,
            "username": username,
            "status": "online",
            "pid": os.getpid(),
            "login_time": _now(),
        }
        try:
            self.sessions.add(session_id, record)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", self.client_id)
        return session_id

    def logout(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            return
        self.sessions.remove(session_id)
        log_operation(record["username"], "LOGOUT", "-", "SUCCESS", record["client_id"])

    # ----------------------------------------------------------- file operations

    def create_file(self, session_id, file_name, permission):
        record = self._session(session_id)
        username = record["username"]
        try:
            validate_file_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission level. Use full, writable, readonly, or private.")
            fid = make_file_id(username, file_name)
            lock = self._lock_file(fid)
            try:
                if self.index.all().get(fid) is not None:
                    raise FSError("File already exists.")
                written = self.replicas.write_all(username, fid, "")
                now = _now()
                meta = {
                    "owner": username,
                    "name": file_name,
                    "permission": permission,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "sha256": sha256_text(""),
                    "replicas": list(self.servers),
                    "written_to": written,
                }

                def add(files):
                    files[fid] = meta

                self.index.mutate(add)
                self._enqueue(fid, record["client_id"], username, "CREATE_FILE")
            finally:
                lock.release()
        except FSError as exc:
            self._failed(username, "CREATE_FILE", file_name, exc)
            raise
        log_operation(username, "CREATE_FILE", file_name, "SUCCESS", "permission=" + permission)

    def read_file(self, session_id, file_name):
        record = self._session(session_id)
        username = record["username"]
        try:
            fid = self._resolve(username, file_name)
            meta = self._meta(fid)
            check_access(username, fid, meta, READ)
            outcome = self.replicas.synchronize(meta["owner"], fid, meta.get("sha256"))
            if outcome["recovered"]:
                log_operation(username, "RECOVER_REPLICA", fid, "SUCCESS",
                              "servers=" + ",".join(outcome["recovered"]))
            if outcome["content"] is None:
                raise FSError("File data is unavailable: all replicas are missing or corrupted.")
        except FSError as exc:
            self._failed(username, "READ_FILE", file_name, exc)
            raise
        log_operation(username, "READ_FILE", fid, "SUCCESS")
        return outcome["content"]

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        username = record["username"]
        try:
            size = len(content.encode("utf-8"))
            if size > self.max_file_size:
                raise FSError("File exceeds the maximum size of 500KB.")
            fid = self._resolve(username, file_name)
            lock = self._lock_file(fid)
            try:
                meta = self._meta(fid)
                check_access(username, fid, meta, WRITE)
                self.replicas.write_all(meta["owner"], fid, content)
                digest = sha256_text(content)
                now = _now()

                def update(files):
                    entry = files.get(fid)
                    if entry is None:
                        raise FSError("File not found.")
                    entry.update(size=size, sha256=digest, modified=now)

                self.index.mutate(update)
                self._enqueue(fid, record["client_id"], username, "WRITE_FILE")
            finally:
                lock.release()
        except FSError as exc:
            self._failed(username, "WRITE_FILE", file_name, exc)
            raise
        log_operation(username, "WRITE_FILE", fid, "SUCCESS", "size=%d" % size)

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        username = record["username"]
        try:
            fid = self._resolve(username, file_name)
            lock = self._lock_file(fid)
            try:
                meta = self._meta(fid)
                check_access(username, fid, meta, DELETE)
                self.replicas.remove_all(meta["owner"], fid)

                def remove(files):
                    files.pop(fid, None)

                self.index.mutate(remove)
                self._enqueue(fid, record["client_id"], username, "DELETE_FILE")
            finally:
                lock.release()
        except FSError as exc:
            self._failed(username, "DELETE_FILE", file_name, exc)
            raise
        log_operation(username, "DELETE_FILE", fid, "SUCCESS")

    def search_files(self, session_id, keyword):
        username = self._session(session_id)["username"]
        needle = keyword.lower()
        locations = self._scan_storage()
        results = []
        for fid, meta in sorted(self.index.all().items()):
            if needle not in meta.get("name", "").lower():
                continue
            if fid not in locations:
                continue
            if not is_allowed(username, meta, READ):
                continue
            results.append({
                "file_id": fid,
                "name": meta.get("name"),
                "owner": meta.get("owner"),
                "locations": sorted(locations[fid]),
            })
        log_operation(username, "SEARCH", keyword, "SUCCESS", "matches=%d" % len(results))
        return results

    def list_files(self, session_id, owner=None):
        username = self._session(session_id)["username"]
        owner = owner or username
        results = []
        for fid, meta in sorted(self.index.all().items()):
            if meta.get("owner") != owner:
                continue
            if not is_allowed(username, meta, READ):
                continue
            results.append({
                "file_id": fid,
                "name": meta.get("name"),
                "owner": owner,
                "permission": meta.get("permission"),
                "size": meta.get("size", 0),
                "replicas": self.replicas.inspect_all(owner, fid, meta.get("sha256")),
            })
        return results

    # ----------------------------------------------------------- integrity and status

    def check_integrity(self, session_id):
        record = self._session(session_id)
        username = record["username"]
        results = []
        for fid, meta in sorted(self.index.all().items()):
            outcome = self.replicas.synchronize(meta["owner"], fid, meta.get("sha256"))
            statuses = outcome["statuses"]
            recovered = outcome["recovered"]
            degraded = [s for s in self.servers if statuses.get(s) != "OK" and s not in recovered]
            if outcome["content"] is None:
                status = "DATA_LOST"
            elif degraded:
                status = "DEGRADED"
            elif recovered:
                status = "RECOVERED"
            else:
                status = "CONSISTENT"
            if recovered:
                log_operation(username, "RECOVER_REPLICA", fid, "SUCCESS",
                              "servers=" + ",".join(recovered))
            results.append({
                "file_id": fid,
                "owner": meta.get("owner"),
                "status": status,
                "replicas": statuses,
                "recovered": recovered,
            })
        log_operation(username, "INTEGRITY_CHECK", "-", "SUCCESS", "files=%d" % len(results))
        return results

    def system_status(self):
        active = self.sessions.active()
        distribution = {s: 0 for s in self.servers}
        for _fid, locs in self._scan_storage().items():
            for server in locs:
                if server in distribution:
                    distribution[server] += 1
        return {
            "active_sessions": len(active),
            "max_clients": self.sessions.max_clients,
            "active_clients": [{"client_id": r.get("client_id"), "username": r.get("username")} for r in active],
            "servers": self.replicas.server_status(),
            "distribution": distribution,
            "file_count": len(self.index.all()),
        }

    # ----------------------------------------------------------- system management

    def init_system(self):
        ensure_directories()

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/. config/ is preserved."""
        for root in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(root):
                continue
            for entry in os.listdir(root):
                path = os.path.join(root, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_directories()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
