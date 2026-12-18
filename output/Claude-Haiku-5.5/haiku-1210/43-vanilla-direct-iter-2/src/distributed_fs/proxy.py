"""Proxy server: mediates every request between clients and storage servers."""

import os
import time
from contextlib import contextmanager

from distributed_fs import config, oplog, opqueue
from distributed_fs.errors import FSError
from distributed_fs.locking import LockManager
from distributed_fs.permissions import LEVELS, PermissionStore, is_allowed
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import MetadataStore, StorageManager, checksum

BUSY_MESSAGE = "File is being written by another process, please retry later."
METADATA_BUSY = "Metadata store is busy, please retry later."
METADATA_LOCK = "metadata"
METADATA_WAIT = 5.0
INVALID_CHARS = set('/\\:*?"<>|')


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        self.system_config = config.initialize_system()
        self.max_file_size = int(self.system_config.get("max_file_size", config.DEFAULT_SYSTEM_CONFIG["max_file_size"]))
        self.locks = LockManager(config.TEMP_DIR, self.system_config["operation_timeout"])
        self.sessions = SessionManager(config.SESSIONS_FILE, self.system_config["max_clients"], self.locks)
        self.storage = StorageManager(config.server_paths(self.system_config))
        self.metadata = MetadataStore(config.METADATA_FILE)
        self.permissions = PermissionStore(config.PERMISSIONS_FILE)
        self.owner_tag = str(os.getpid())

    # ----- helpers -----

    @contextmanager
    def _lock(self, name, wait=0.0, message=BUSY_MESSAGE):
        if not self.locks.try_acquire(name, self.owner_tag, wait=wait):
            raise FSError(message)
        try:
            yield
        finally:
            self.locks.release(name)

    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        info = self.sessions.get(session_id)
        if info is None:
            raise FSError("Session is invalid or has expired. Please login again.")
        return info

    @staticmethod
    def _file_id(owner, file_name):
        return f"{owner}_{file_name}"

    def _resolve(self, username, file_name, metadata):
        """Own file first, otherwise another user's file of that name."""
        own = self._file_id(username, file_name)
        if own in metadata:
            return own
        for fid in sorted(metadata):
            if metadata[fid].get("file_name") == file_name:
                return fid
        return None

    @staticmethod
    def _validate_name(file_name):
        if (not file_name or file_name in (".", "..") or len(file_name) > 200
                or any(c in INVALID_CHARS for c in file_name)
                or any(ord(c) < 32 for c in file_name)):
            raise FSError("Invalid file name.")

    def _check(self, username, file_id, owner, operation):
        level = self.permissions.get(file_id)
        allowed = is_allowed(level, username == owner, operation)
        oplog.log_operation(
            username, "PERMISSION_CHECK", file_id,
            "ALLOWED" if allowed else "DENIED",
            f"operation={operation} permission={level}",
        )
        if not allowed:
            raise FSError("Permission denied.")

    def _repair(self, owner, file_id, content):
        started = time.monotonic()
        recovered = self.storage.repair(owner, file_id, content)
        if not recovered:
            return []
        elapsed = time.monotonic() - started
        try:
            with self._lock(METADATA_LOCK, METADATA_WAIT, METADATA_BUSY):
                meta = self.metadata.load()
                if file_id in meta:
                    meta[file_id]["replicas"] = self.storage.present_replicas(owner, file_id)
                    self.metadata.save(meta)
        except FSError:
            pass
        oplog.log_operation(
            "system", "RECOVERY", file_id, "SUCCESS",
            f"recovered={','.join(recovered)} time={elapsed:.3f}s",
        )
        return recovered

    # ----- sessions -----

    def login(self, username, password):
        users = config.load_users()
        record = users.get(username)
        if not isinstance(record, dict):
            oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED", "unknown user")
            raise FSError("User does not exist.")
        if record.get("password") != password:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid password")
            raise FSError("Invalid password.")
        session_id, client_id = self.sessions.create(username)
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client_id={client_id}")
        return session_id

    def logout(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            return
        self.sessions.remove(session_id)
        oplog.log_operation(info["username"], "LOGOUT", "-", "SUCCESS", f"client_id={info['client_id']}")

    # ----- file operations -----

    def create_file(self, session_id, file_name, permission):
        info = self._session(session_id)
        user = info["username"]
        self._validate_name(file_name)
        if permission not in LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        file_id = self._file_id(user, file_name)
        try:
            with self._lock(file_id):
                with self._lock(METADATA_LOCK, METADATA_WAIT, METADATA_BUSY):
                    meta = self.metadata.load()
                    if file_id in meta:
                        raise FSError("File already exists.")
                    replicas = self.storage.write_replicas(user, file_id, "")
                    meta[file_id] = {
                        "owner": user,
                        "file_name": file_name,
                        "created": _now(),
                        "updated": _now(),
                        "size": 0,
                        "checksum": checksum(""),
                        "replicas": replicas,
                    }
                    self.metadata.save(meta)
                    self.permissions.set(file_id, permission)
                opqueue.append(file_id, info["client_id"], "CREATE_FILE", "completed")
        except FSError as exc:
            oplog.log_operation(user, "CREATE_FILE", file_id, "FAILED", exc.message)
            raise
        oplog.log_operation(user, "CREATE_FILE", file_id, "SUCCESS",
                            f"permission={permission} replicas={','.join(replicas)}")

    def read_file(self, session_id, file_name):
        info = self._session(session_id)
        user = info["username"]
        meta = self.metadata.load()
        file_id = self._resolve(user, file_name, meta)
        if file_id is None:
            oplog.log_operation(user, "READ_FILE", file_name, "FAILED", "file not found")
            raise FSError("File not found.")
        owner = meta[file_id]["owner"]
        self._check(user, file_id, owner, "read")
        content = self.storage.read_any(owner, file_id)
        self._repair(owner, file_id, content)
        oplog.log_operation(user, "READ_FILE", file_id, "SUCCESS", f"size={len(content)}")
        return content

    def write_file(self, session_id, file_name, content):
        info = self._session(session_id)
        user = info["username"]
        content = "" if content is None else str(content)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        meta = self.metadata.load()
        file_id = self._resolve(user, file_name, meta)
        if file_id is None:
            raise FSError("File not found.")
        owner = meta[file_id]["owner"]
        self._check(user, file_id, owner, "write")
        try:
            with self._lock(file_id):
                with self._lock(METADATA_LOCK, METADATA_WAIT, METADATA_BUSY):
                    meta = self.metadata.load()
                    entry = meta.get(file_id)
                    if entry is None:
                        raise FSError("File not found.")
                    replicas = self.storage.write_replicas(owner, file_id, content)
                    entry.update(size=size, checksum=checksum(content), updated=_now(), replicas=replicas)
                    self.metadata.save(meta)
                opqueue.append(file_id, info["client_id"], "WRITE_FILE", "completed")
        except FSError as exc:
            oplog.log_operation(user, "WRITE_FILE", file_id, "FAILED", exc.message)
            raise
        oplog.log_operation(user, "WRITE_FILE", file_id, "SUCCESS",
                            f"size={size} replicas={','.join(replicas)}")

    def delete_file(self, session_id, file_name):
        info = self._session(session_id)
        user = info["username"]
        meta = self.metadata.load()
        file_id = self._resolve(user, file_name, meta)
        if file_id is None:
            raise FSError("File not found.")
        owner = meta[file_id]["owner"]
        self._check(user, file_id, owner, "delete")
        try:
            with self._lock(file_id):
                with self._lock(METADATA_LOCK, METADATA_WAIT, METADATA_BUSY):
                    meta = self.metadata.load()
                    if file_id not in meta:
                        raise FSError("File not found.")
                    self.storage.delete_replicas(owner, file_id)
                    del meta[file_id]
                    self.metadata.save(meta)
                    self.permissions.remove(file_id)
                opqueue.append(file_id, info["client_id"], "DELETE_FILE", "completed")
        except FSError as exc:
            oplog.log_operation(user, "DELETE_FILE", file_id, "FAILED", exc.message)
            raise
        oplog.log_operation(user, "DELETE_FILE", file_id, "SUCCESS", "")

    def search_files(self, session_id, keyword):
        info = self._session(session_id)
        user = info["username"]
        key = (keyword or "").lower()
        meta = self.metadata.load()
        results = []
        for fid in sorted(meta):
            entry = meta[fid]
            name = entry.get("file_name", fid)
            if key and key not in name.lower():
                continue
            if not is_allowed(self.permissions.get(fid), user == entry["owner"], "read"):
                continue
            results.append({
                "file_id": fid,
                "owner": entry["owner"],
                "file_name": name,
                "replicas": self.storage.present_replicas(entry["owner"], fid),
            })
        oplog.log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id):
        info = self._session(session_id)
        user = info["username"]
        meta = self.metadata.load()
        rows = []
        for fid in sorted(meta):
            entry = meta[fid]
            if entry["owner"] != user:
                continue
            rows.append({
                "file_id": fid,
                "file_name": entry.get("file_name", fid),
                "owner": entry["owner"],
                "permission": self.permissions.get(fid),
                "size": entry.get("size", 0),
                "replicas": self.storage.present_replicas(entry["owner"], fid),
            })
        oplog.log_operation(user, "LIST_FILES", "-", "SUCCESS", f"count={len(rows)}")
        return rows

    # ----- system operations -----

    def integrity_check(self):
        with self._lock(METADATA_LOCK, METADATA_WAIT, METADATA_BUSY):
            meta = self.metadata.load()
            records = self.storage.check_integrity(meta)
            for record in records:
                fid = record["file_id"]
                if fid in meta:
                    meta[fid]["replicas"] = self.storage.present_replicas(meta[fid]["owner"], fid)
            self.metadata.save(meta)
        oplog.log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(records)}")
        return records

    def status(self):
        health = self.storage.health()
        meta = self.metadata.load()
        distribution = {}
        counts = {name: 0 for name in health}
        for fid in sorted(meta):
            entry = meta[fid]
            replicas = self.storage.present_replicas(entry["owner"], fid)
            distribution[fid] = replicas
            for name in replicas:
                counts[name] = counts.get(name, 0) + 1
        servers = {name: {"online": health[name], "files": counts.get(name, 0)} for name in health}
        return {
            "active_sessions": self.sessions.active(),
            "max_clients": int(self.system_config["max_clients"]),
            "servers": servers,
            "distribution": distribution,
        }

    def cleanup(self):
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        import shutil
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        config.initialize_system()
        oplog.log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
