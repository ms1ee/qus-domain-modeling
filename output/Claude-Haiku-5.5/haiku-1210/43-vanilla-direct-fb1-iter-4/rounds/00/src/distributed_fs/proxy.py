"""Proxy server: validates sessions, enforces permissions, manages locks, queues,
metadata and delegates storage to the storage servers."""
import contextlib
import os
import shutil
import time
import uuid

from distributed_fs import config
from distributed_fs.errors import FSError, FileBusy, InvalidInput, NotFound, NotLoggedIn, PermissionDenied
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.permissions import check_permission, permission_of
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import Storage, sha256_bytes

READ_LOCK_WAIT = 1.0
WRITE_LOCK_WAIT = 0.5
MAX_QUEUE_ENTRIES = 100
INVALID_NAME_CHARS = set('/\\:*?"<>|')


def validate_file_name(name):
    if (
        not name
        or name in (".", "..")
        or name.startswith(".")
        or any(c in INVALID_NAME_CHARS for c in name)
        or any(ord(c) < 32 for c in name)
    ):
        raise InvalidInput("Invalid file name.")
    return name


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _set_queue_status(queue, entry_id, status):
    for entry in queue:
        if entry.get("id") == entry_id:
            entry["status"] = status
            break


class Proxy:
    def __init__(self):
        config.ensure_config_files()
        self.system_config = config.load_system_config()
        self.operation_timeout = float(self.system_config.get("operation_timeout", config.OPERATION_TIMEOUT_SECONDS))
        self.storage = Storage(self.system_config["storage_servers"], self.system_config.get("replicas", 2))
        self.sessions = SessionManager(self.system_config.get("max_clients", 3))

    # ------------------------------------------------------------------ sessions
    def login(self, client_id, username, password):
        """Returns (ok, session_id, message)."""
        users = config.load_json(config.USERS_FILE, config.DEFAULT_USERS)
        entry = users.get(username)
        if entry is None:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", f"client={client_id}, reason=unknown user")
            return False, None, "User does not exist."
        expected = entry.get("password") if isinstance(entry, dict) else entry
        if expected != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", f"client={client_id}, reason=bad password")
            return False, None, "Incorrect password."
        session_id = self.sessions.create(client_id, username)
        if session_id is None:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", f"client={client_id}, reason=max clients")
            return False, None, "Maximum number of clients reached."
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return True, session_id, "Login successful."

    def logout(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            return False
        self.sessions.remove(session_id)
        log_operation(info["username"], "LOGOUT", "-", "SUCCESS", f"client={info['client_id']}")
        return True

    def _require_session(self, session_id):
        info = self.sessions.get(session_id)
        if info is None:
            raise NotLoggedIn()
        return info

    # ----------------------------------------------------------- metadata helpers
    def _load_meta(self):
        return config.load_json(config.METADATA_FILE, {})

    def _update_meta(self, mutator):
        return config.update_json(config.METADATA_FILE, mutator, default={}, lock_name="metadata")

    def _patch_meta(self, file_id, fields):
        def mutator(meta):
            if file_id in meta:
                meta[file_id].update(fields)

        self._update_meta(mutator)

    def _update_permissions(self, mutator):
        return config.update_json(config.PERMISSIONS_FILE, mutator, default={}, lock_name="permissions")

    def _resolve(self, username, file_name):
        """Own file first, otherwise another user's file with the same name."""
        validate_file_name(file_name)
        meta = self._load_meta()
        own = f"{username}_{file_name}"
        if own in meta:
            return own, meta[own]
        for file_id in sorted(meta):
            if meta[file_id].get("name") == file_name:
                return file_id, meta[file_id]
        return None, None

    def _authorize(self, info, file_id, meta, operation):
        level = permission_of(file_id)
        granted = check_permission(meta["owner"], info["username"], level, operation)
        log_permission_check(info["username"], info["client_id"], operation, file_id, level, granted)
        if not granted:
            raise PermissionDenied()

    # --------------------------------------------------------- locks and queues
    @contextlib.contextmanager
    def _file_lock(self, file_id, shared=False, wait=WRITE_LOCK_WAIT):
        lock = FileLock(
            os.path.join(config.TEMP_DIR, f"lock_{file_id}.lock"),
            timeout=wait,
            stale_after=self.operation_timeout,
            shared=shared,
        )
        if not lock.acquire():
            raise FileBusy()
        try:
            yield
        finally:
            lock.release()

    def _queue_path(self, file_id):
        return os.path.join(config.TEMP_DIR, f"queue_{file_id}.json")

    def _queue_update(self, file_id, mutator):
        return config.update_json(self._queue_path(file_id), mutator, default=[], lock_name=f"queue_{file_id}")

    def _run_queued(self, file_id, client_id, operation, func):
        """Record the operation in the per-file queue file, run it, then mark its status."""
        entry_id = uuid.uuid4().hex

        def add(queue):
            queue.append({
                "id": entry_id,
                "client_id": client_id,
                "timestamp": time.time(),
                "operation": operation,
                "status": "pending",
            })
            del queue[:-MAX_QUEUE_ENTRIES]

        self._queue_update(file_id, add)
        status = "failed"
        try:
            result = func()
            status = "done"
            return result
        finally:
            self._queue_update(file_id, lambda q: _set_queue_status(q, entry_id, status))

    # --------------------------------------------------------------- file ops
    def check_access(self, session_id, file_name, operation):
        """Verify permission for an operation before it is served (e.g. from cache)."""
        info = self._require_session(session_id)
        file_id, meta = self._resolve(info["username"], file_name)
        if file_id is None:
            raise NotFound()
        self._authorize(info, file_id, meta, operation)
        return file_id

    def create_file(self, session_id, file_name, permission):
        info = self._require_session(session_id)
        validate_file_name(file_name)
        if permission not in config.PERMISSION_LEVELS:
            raise InvalidInput("Invalid permission. Choose one of: full, writable, readonly, private.")
        user = info["username"]
        file_id = f"{user}_{file_name}"

        def operation():
            with self._file_lock(file_id):
                if file_id in self._load_meta():
                    raise FSError("File already exists.")
                data = b""
                servers = self.storage.write_replicas(user, file_id, data)
                now = _now()

                def add(meta):
                    meta[file_id] = {
                        "owner": user,
                        "name": file_name,
                        "created": now,
                        "modified": now,
                        "size": 0,
                        "checksum": sha256_bytes(data),
                        "replicas": servers,
                    }

                self._update_meta(add)
                self._update_permissions(lambda p: p.__setitem__(file_id, permission))
                return servers

        servers = self._run_queued(file_id, info["client_id"], "CREATE_FILE", operation)
        log_operation(
            user, "CREATE_FILE", file_id, "SUCCESS",
            f"client={info['client_id']}, permission={permission}, replicas={','.join(servers)}",
        )

    def read_file(self, session_id, file_name):
        info = self._require_session(session_id)
        user = info["username"]
        file_id, meta = self._resolve(user, file_name)
        if file_id is None:
            raise NotFound()
        self._authorize(info, file_id, meta, "read")

        def operation():
            with self._file_lock(file_id, shared=True, wait=READ_LOCK_WAIT):
                current = self._load_meta().get(file_id)
                if current is None:
                    raise NotFound()
                return self._read_content(file_id, current)

        content = self._run_queued(file_id, info["client_id"], "READ_FILE", operation)
        log_operation(user, "READ_FILE", file_id, "SUCCESS", f"client={info['client_id']}, source=storage")
        return content

    def _read_content(self, file_id, meta):
        owner = meta["owner"]
        checksum = meta.get("checksum", sha256_bytes(b""))
        data = self.storage.read_verified(owner, file_id, checksum)
        if data is None:
            raise FSError("File content is unavailable on all storage servers.")
        recovered = self.storage.repair(owner, file_id, checksum, data)
        servers = self.storage.locate(owner, file_id, checksum)
        self._patch_meta(file_id, {"replicas": servers})
        if recovered:
            log_operation(owner, "RECOVER_REPLICA", file_id, "SUCCESS", f"servers={','.join(recovered)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        info = self._require_session(session_id)
        user = info["username"]
        file_id, meta = self._resolve(user, file_name)
        if file_id is None:
            raise NotFound()
        self._authorize(info, file_id, meta, "write")
        data = content.encode("utf-8")
        if len(data) > config.MAX_FILE_BYTES:
            raise InvalidInput("File exceeds the 500KB size limit.")

        def operation():
            with self._file_lock(file_id):
                current = self._load_meta().get(file_id)
                if current is None:
                    raise NotFound()
                servers = self.storage.write_replicas(current["owner"], file_id, data)
                self._patch_meta(file_id, {
                    "size": len(data),
                    "checksum": sha256_bytes(data),
                    "replicas": servers,
                    "modified": _now(),
                })
                return servers

        servers = self._run_queued(file_id, info["client_id"], "WRITE_FILE", operation)
        log_operation(
            user, "WRITE_FILE", file_id, "SUCCESS",
            f"client={info['client_id']}, size={len(data)}, replicas={','.join(servers)}",
        )

    def delete_file(self, session_id, file_name):
        info = self._require_session(session_id)
        user = info["username"]
        file_id, meta = self._resolve(user, file_name)
        if file_id is None:
            raise NotFound()
        self._authorize(info, file_id, meta, "delete")

        def operation():
            with self._file_lock(file_id):
                current = self._load_meta().get(file_id)
                if current is None:
                    raise NotFound()
                self.storage.remove_replicas(current["owner"], file_id)

                def drop(m):
                    m.pop(file_id, None)

                self._update_meta(drop)
                self._update_permissions(lambda p: p.pop(file_id, None))

        self._run_queued(file_id, info["client_id"], "DELETE_FILE", operation)
        log_operation(user, "DELETE_FILE", file_id, "SUCCESS", f"client={info['client_id']}")

    def search(self, session_id, keyword):
        info = self._require_session(session_id)
        user = info["username"]
        meta = self._load_meta()
        keyword_l = keyword.lower()
        found = {}
        for server in self.storage.server_names:
            base = self.storage.server_dir(server)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_id in os.listdir(owner_dir):
                    entry = meta.get(file_id)
                    if entry is None or keyword_l not in entry.get("name", "").lower():
                        continue
                    found.setdefault(file_id, set()).add(server)
        results = []
        for file_id in sorted(found):
            entry = meta[file_id]
            level = permission_of(file_id)
            if not check_permission(entry["owner"], user, level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "name": entry["name"],
                "owner": entry["owner"],
                "servers": sorted(found[file_id]),
            })
        log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"client={info['client_id']}, matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        info = self._require_session(session_id)
        user = info["username"]
        target = owner or user
        meta = self._load_meta()
        rows = []
        for file_id in sorted(meta):
            entry = meta[file_id]
            if entry.get("owner") != target:
                continue
            level = permission_of(file_id)
            if not check_permission(entry["owner"], user, level, "read"):
                continue
            checksum = entry.get("checksum", sha256_bytes(b""))
            rows.append({
                "file_id": file_id,
                "name": entry.get("name", file_id),
                "owner": entry["owner"],
                "permission": level,
                "size": entry.get("size", 0),
                "servers": self.storage.locate(entry["owner"], file_id, checksum),
            })
        return rows

    # ------------------------------------------------------ integrity and status
    def integrity_check(self):
        """Verify existence and content of every replica; repair when possible."""
        meta = self._load_meta()
        lines = []
        for file_id in sorted(meta):
            entry = meta[file_id]
            owner = entry["owner"]
            checksum = entry.get("checksum", sha256_bytes(b""))
            statuses = self.storage.replica_statuses(owner, file_id, checksum)
            repaired = False
            if any(s in ("MISSING", "CORRUPTED", "UNREADABLE") for s in statuses.values()):
                data = self.storage.read_verified(owner, file_id, checksum)
                if data is not None:
                    self.storage.repair(owner, file_id, checksum, data)
                    statuses = self.storage.replica_statuses(owner, file_id, checksum)
                    repaired = True
            available = {s: v for s, v in statuses.items() if v != "UNAVAILABLE"}
            if not any(v == "OK" for v in available.values()):
                overall = "LOST"
            elif all(v == "OK" for v in available.values()):
                overall = "REPAIRED" if repaired else "CONSISTENT"
            else:
                overall = "INCONSISTENT"
            detail = ", ".join(f"{s}={v}" for s, v in sorted(statuses.items()))
            lines.append(f"{file_id}: {overall} [{detail}]")
        log_operation("system", "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(lines)}")
        return lines

    def status(self):
        active = self.sessions.list_active()
        meta = self._load_meta()
        files = {}
        for file_id in sorted(meta):
            entry = meta[file_id]
            files[file_id] = self.storage.locate(
                entry["owner"], file_id, entry.get("checksum", sha256_bytes(b""))
            )
        return {
            "active_sessions": active,
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.health_status(),
            "files": files,
        }

    def get_config(self):
        return {
            "storage_servers": len(self.storage.server_names),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config.get("cache_size", 5)),
            "operation_timeout": self.operation_timeout,
        }

    # ------------------------------------------------------------- system ops
    def initialize(self):
        config.ensure_config_files()
        for server in self.storage.server_names:
            os.makedirs(self.storage.server_dir(server), exist_ok=True)

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); config/ is preserved."""
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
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
        config.ensure_directories()
