"""Proxy server: sessions, permission checks, replication and logging."""
import os
import re
import shutil
import time

from distributed_fs.config import (
    CLIENTS_DIR,
    LOG_FILE,
    LOGS_DIR,
    PERMISSIONS_FILE,
    PERMISSION_LEVELS,
    SERVER_IDS,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_config_files,
    ensure_dirs,
    load_system_config,
)
from distributed_fs.errors import (
    AuthError,
    FileBusy,
    FileNotFound,
    FSError,
    MaxClientsError,
    PermissionDenied,
    StorageError,
)
from distributed_fs.locking import FileLock
from distributed_fs.logger import OperationLogger
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.permissions import PermissionManager
from distributed_fs.sessions import SessionManager, authenticate
from distributed_fs.storage import StorageCluster, sha256_bytes

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
READ_WAIT_SECONDS = 5


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_dirs()
        ensure_config_files()
        self.system_config = load_system_config()
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_bytes = int(self.system_config["max_file_size_bytes"])
        self.logger = OperationLogger(LOG_FILE)
        self.sessions = SessionManager(self.max_clients, self.operation_timeout)
        self.permissions = PermissionManager(PERMISSIONS_FILE, self.operation_timeout)
        self.storage = StorageCluster(SERVERS_DIR, SERVER_IDS, self.operation_timeout)
        self.queue = OperationQueue(TEMP_DIR)
        self.storage.ensure_layout()

    # ----- system ---------------------------------------------------------
    def initialize(self):
        ensure_dirs()
        ensure_config_files()
        self.storage.ensure_layout()

    def config(self):
        return dict(self.system_config)

    def cleanup(self):
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for entry in os.listdir(base):
                path = os.path.join(base, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_dirs()
        self.storage.ensure_layout()

    # ----- sessions -------------------------------------------------------
    def _session(self, session_id):
        rec = self.sessions.get(session_id)
        if rec is None:
            raise FSError("Please login first.")
        return rec["username"], rec["client_id"]

    def login(self, username, password, client_id):
        if not authenticate(username, password):
            self.logger.log(username, "LOGIN_FAILED", "-", "FAILED", client_id, "invalid credentials")
            raise AuthError()
        try:
            session_id = self.sessions.login(username, client_id, os.getpid())
        except MaxClientsError:
            self.logger.log(username, "LOGIN_FAILED", "-", "REJECTED", client_id, "maximum clients reached")
            raise
        self.logger.log(username, "LOGIN_SUCCESS", "-", "SUCCESS", client_id, "session=" + session_id)
        return session_id

    def logout(self, session_id):
        rec = self.sessions.get(session_id)
        if rec is None:
            return
        self.sessions.logout(session_id)
        self.logger.log(rec["username"], "LOGOUT", "-", "SUCCESS", rec["client_id"])

    # ----- helpers --------------------------------------------------------
    def _resolve(self, username, file_name):
        meta = self.storage.load_meta()
        own_id = "%s_%s" % (username, file_name)
        if own_id in meta:
            return own_id, meta[own_id]
        matches = sorted(fid for fid, entry in meta.items() if entry.get("file_name") == file_name)
        if matches:
            return matches[0], meta[matches[0]]
        return None, None

    def _require(self, username, file_name):
        file_id, meta = self._resolve(username, file_name)
        if meta is None:
            raise FileNotFound()
        return file_id, meta

    def _check(self, username, client_id, file_id, meta, operation):
        owner = meta.get("owner", "")
        level = self.permissions.get_level(file_id) or "private"
        allowed = PermissionManager.is_allowed(level, owner, username, operation)
        verdict = "ALLOWED" if allowed else "DENIED"
        self.logger.log(username, "PERMISSION_CHECK", file_id, verdict, client_id,
                        "operation=%s permission=%s" % (operation, level))
        if not allowed:
            raise PermissionDenied()

    def _wait_readable(self, file_id):
        lock = FileLock("file_" + file_id, TEMP_DIR, self.operation_timeout)
        if not lock.wait_free(READ_WAIT_SECONDS):
            raise FileBusy()

    def _mutate(self, username, client_id, file_id, operation, fn, detail=""):
        """Run a write-type operation under the per-file exclusive lock."""
        lock = FileLock("file_" + file_id, TEMP_DIR, self.operation_timeout)
        if not lock.acquire(wait=0):
            self.logger.log(username, operation, file_id, "BUSY", client_id, "locked by another process")
            raise FileBusy()
        qpath = self.queue.enqueue(client_id, operation, file_id)
        try:
            result = fn()
        except FSError as exc:
            self.queue.complete(qpath, "failed")
            self.logger.log(username, operation, file_id, "FAILED", client_id, exc.message)
            raise
        else:
            self.queue.complete(qpath, "completed")
            self.logger.log(username, operation, file_id, "SUCCESS", client_id, detail)
            return result
        finally:
            lock.release()

    # ----- file operations ------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        username, client_id = self._session(session_id)
        if not file_name or not NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Choose from: full, writable, readonly, private.")
        file_id = "%s_%s" % (username, file_name)

        def apply():
            if file_id in self.storage.load_meta():
                raise FSError("File already exists.")
            written = self.storage.write_replicas(username, file_id, b"")
            stamp = _now()
            meta = {
                "file_id": file_id,
                "file_name": file_name,
                "owner": username,
                "created_at": stamp,
                "updated_at": stamp,
                "size": 0,
                "checksum": sha256_bytes(b""),
                "replicas": written,
            }
            self.storage.update_meta(lambda data: data.__setitem__(file_id, meta))
            self.permissions.set_level(file_id, permission)
            return None

        self._mutate(username, client_id, file_id, "CREATE_FILE", apply, "permission=" + permission)

    def read_file(self, session_id, file_name):
        username, client_id = self._session(session_id)
        file_id, meta = self._require(username, file_name)
        self._check(username, client_id, file_id, meta, "read")
        try:
            self._wait_readable(file_id)
            content, repaired, _ = self.storage.read_verified(meta["owner"], file_id, meta.get("checksum"))
            if content is None:
                raise StorageError("No valid replica available for this file.")
        except FSError as exc:
            self.logger.log(username, "READ_FILE", file_id, "FAILED", client_id, exc.message)
            raise
        for sid in repaired:
            self.logger.log(username, "RECOVERY", file_id, "SUCCESS", client_id,
                            "replica on %s restored" % sid)
        self.logger.log(username, "READ_FILE", file_id, "SUCCESS", client_id)
        return content.decode("utf-8", errors="replace")

    def check_read(self, session_id, file_name, cache_hit=False):
        """Verify read permission; optionally record a cache hit. Returns file id."""
        username, client_id = self._session(session_id)
        file_id, meta = self._require(username, file_name)
        self._check(username, client_id, file_id, meta, "read")
        if cache_hit:
            self.logger.log(username, "READ_CACHE_HIT", file_id, "HIT", client_id,
                            "served from local cache")
        return file_id

    def write_file(self, session_id, file_name, content):
        username, client_id = self._session(session_id)
        data = content.encode("utf-8")
        if len(data) > self.max_file_bytes:
            raise FSError("File exceeds the 500KB size limit.")
        file_id, meta = self._require(username, file_name)
        self._check(username, client_id, file_id, meta, "write")
        owner = meta["owner"]

        def apply():
            written = self.storage.write_replicas(owner, file_id, data)
            stamp = _now()

            def update(data_map):
                entry = data_map.get(file_id)
                if entry is None:
                    raise FileNotFound()
                entry.update({
                    "size": len(data),
                    "checksum": sha256_bytes(data),
                    "updated_at": stamp,
                    "replicas": written,
                })
            self.storage.update_meta(update)
            return None

        self._mutate(username, client_id, file_id, "WRITE_FILE", apply, "size=%d" % len(data))

    def delete_file(self, session_id, file_name):
        username, client_id = self._session(session_id)
        file_id, meta = self._require(username, file_name)
        self._check(username, client_id, file_id, meta, "delete")
        owner = meta["owner"]

        def apply():
            self.storage.delete_replicas(owner, file_id)
            self.storage.update_meta(lambda data_map: data_map.pop(file_id, None))
            self.permissions.remove(file_id)
            return None

        self._mutate(username, client_id, file_id, "DELETE_FILE", apply)

    def search_files(self, session_id, keyword, cached_names=()):
        username, _ = self._session(session_id)
        needle = (keyword or "").lower()
        meta = self.storage.load_meta()
        found = {}
        for sid in self.storage.server_ids:
            for owner, stored_name in self.storage.files_on(sid):
                entry = found.setdefault(stored_name, {"owner": owner, "servers": []})
                entry["servers"].append(sid)
        results = []
        for file_id, info in sorted(found.items()):
            owner = info["owner"]
            if file_id in meta:
                name = meta[file_id].get("file_name", file_id)
            elif file_id.startswith(owner + "_"):
                name = file_id[len(owner) + 1:]
            else:
                name = file_id
            if needle not in name.lower():
                continue
            level = self.permissions.get_level(file_id) or "private"
            if not PermissionManager.is_allowed(level, owner, username, "read"):
                continue
            results.append({
                "file_id": file_id,
                "file_name": name,
                "owner": owner,
                "servers": sorted(set(info["servers"])),
                "cached": name in cached_names,
            })
        for name in cached_names:
            if needle in name.lower() and not any(r["file_name"] == name for r in results):
                results.append({"file_id": None, "file_name": name, "owner": None,
                                "servers": [], "cached": True})
        return results

    def list_files(self, session_id, owner=None):
        username, _ = self._session(session_id)
        target = owner or username
        rows = []
        for file_id, entry in sorted(self.storage.load_meta().items()):
            if entry.get("owner") != target:
                continue
            rows.append({
                "file_id": file_id,
                "file_name": entry.get("file_name"),
                "owner": target,
                "size": entry.get("size", 0),
                "permission": self.permissions.get_level(file_id) or "private",
                "distribution": self.storage.distribution(target, file_id),
            })
        return rows

    def integrity(self):
        report = []
        for file_id, entry in sorted(self.storage.load_meta().items()):
            owner = entry.get("owner")
            good, repaired, statuses = self.storage.read_verified(owner, file_id, entry.get("checksum"))
            if good is None:
                consistency = "unrecoverable"
            elif repaired:
                consistency = "repaired"
            elif any(state == "offline" for state in statuses.values()):
                consistency = "degraded"
            else:
                consistency = "consistent"
            for sid in repaired:
                self.logger.log(owner, "RECOVERY", file_id, "SUCCESS", "-",
                                "integrity check restored replica on %s" % sid)
            report.append({
                "file_id": file_id,
                "file_name": entry.get("file_name"),
                "consistency": consistency,
                "replicas": statuses,
            })
        return report

    def status(self):
        distribution = {}
        for sid in self.storage.server_ids:
            distribution[sid] = sorted({name for _, name in self.storage.files_on(sid)})
        return {
            "active_clients": self.sessions.active(),
            "storage_servers": self.storage.health(),
            "file_distribution": distribution,
        }
