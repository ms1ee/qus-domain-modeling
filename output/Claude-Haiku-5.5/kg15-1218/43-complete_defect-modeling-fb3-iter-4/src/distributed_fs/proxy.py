"""Proxy server: coordinates sessions, permissions, locking, caching
hand-off and storage servers. Clients talk to the system only through
this class."""
import os
import shutil
import threading

from distributed_fs import config_store, op_log, paths, permissions
from distributed_fs.errors import FileSystemError
from distributed_fs.lock import FileLock
from distributed_fs.op_queue import OperationQueue
from distributed_fs.session_store import SessionStore
from distributed_fs.storage import StorageManager, checksum_of, file_id_for

MAX_NAME_LENGTH = 128
BYTES_PER_KB = 1024
BYTES_PER_MB = 1024 * 1024
FORBIDDEN_NAME_CHARS = '/\\:*?"<>|'


def validate_file_name(name):
    """Raise FileSystemError for unsafe or malformed file names."""
    if (
        not name
        or name in (".", "..")
        or name.startswith(".")
        or len(name) > MAX_NAME_LENGTH
        or any(ch in name for ch in FORBIDDEN_NAME_CHARS)
        or any(ch.isspace() for ch in name)
    ):
        raise FileSystemError("Invalid file name.", 400)


class Proxy:
    """Central service used by clients."""

    def __init__(self):
        config_store.ensure_layout()
        self.system_config = config_store.load_system_config()
        self.system_config["storage_servers"] = list(paths.STORAGE_SERVERS)
        self._lock_timeout = int(self.system_config["operation_timeout"])
        self.storage = StorageManager(paths.STORAGE_SERVERS)
        self.sessions = SessionStore(paths.SESSIONS_FILE, paths.TEMP_DIR, self._lock_timeout)
        self.queue = OperationQueue(paths.TEMP_DIR)
        self._mutex = threading.RLock()

    # ----- helpers -----
    def _require_session(self, session_id):
        session = self.sessions.get_session(session_id) if session_id else None
        if session is None:
            raise FileSystemError("Not logged in. Use: login <username> <password>", 401)
        return session

    def _acquire(self, file_id):
        lock = FileLock(file_id, paths.TEMP_DIR, self._lock_timeout)
        if not lock.acquire():
            raise FileSystemError(
                "File is being written by another process. Please retry later.", 423
            )
        return lock

    def _check_disk(self, extra_bytes):
        limit = int(self.system_config["total_disk_limit_mb"]) * BYTES_PER_MB
        if self.storage.total_size() + extra_bytes > limit:
            raise FileSystemError("Disk space limit exceeded.", 507)

    def _resolve(self, user, file_name, index):
        """Return the owner of file_name: the user's own file first, then
        any other user's file of that name. None if not found."""
        if file_id_for(user, file_name) in index:
            return user
        for owner in sorted(set(index.values())):
            if owner != user and file_id_for(owner, file_name) in index:
                return owner
        return None

    def _checksum(self, file_id):
        entry = permissions.get_entry(file_id)
        return entry.get("checksum") if entry else None

    def _run(self, session, operation, target, func):
        """Execute an operation through the operation queue and log it."""
        username = session["username"]
        ctx = {"target": target, "level": "-"}
        with self._mutex:
            request = self.queue.submit(
                session["client_id"], operation, target, {"user": username}
            )
            try:
                result = func(ctx)
            except FileSystemError as exc:
                op_log.record(
                    username, operation, ctx["target"], ctx["level"],
                    f"FAILED: {exc.message}",
                )
                self.queue.complete(request, exc.status_code, exc.message)
                raise
            except Exception as exc:  # unexpected I/O problems
                message = f"Internal error: {exc}"
                op_log.record(
                    username, operation, ctx["target"], ctx["level"],
                    f"FAILED: {message}",
                )
                self.queue.complete(request, 500, message)
                raise FileSystemError(message, 500)
            op_log.record(username, operation, ctx["target"], ctx["level"], "SUCCESS")
            self.queue.complete(request, 200, "OK")
            return result

    # ----- session management -----
    def login(self, username, password):
        """Authenticate and open a session. Returns the session identifier."""
        users = config_store.load_users()
        user = users.get(username) if isinstance(username, str) else None
        if not isinstance(user, dict) or user.get("password") != password:
            op_log.record(username, "LOGIN_FAILED", "-", "-", "invalid credentials")
            raise FileSystemError("Invalid username or password.", 401)
        with self._mutex:
            opened = self.sessions.open_session(username, int(self.system_config["max_clients"]))
        if opened is None:
            op_log.record(username, "LOGIN_FAILED", "-", "-", "maximum clients reached")
            raise FileSystemError("Maximum number of clients reached.", 403)
        session_id, client_id = opened
        op_log.record(username, "LOGIN_SUCCESS", client_id, "-", "SUCCESS")
        return session_id

    def session_info(self, session_id):
        """Return the session record (username, client_id, ...)."""
        return dict(self._require_session(session_id))

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.close_session(session_id)
        op_log.record(session["username"], "LOGOUT", session["client_id"], "-", "SUCCESS")

    # ----- file operations -----
    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        validate_file_name(file_name)
        permissions.validate_level(permission)

        def op(ctx):
            user = session["username"]
            file_id = file_id_for(user, file_name)
            ctx["target"], ctx["level"] = file_id, permission
            if self.storage.replica_exists(user, file_id):
                raise FileSystemError("File already exists.", 409)
            lock = self._acquire(file_id)
            try:
                self.storage.write_replicas(user, file_id, "")
                permissions.update_entry(
                    file_id,
                    user,
                    {
                        "permission": permission,
                        "checksum": checksum_of(""),
                        "size": 0,
                        "created": op_log.now_text(),
                    },
                )
            finally:
                lock.release()
            return "File created successfully."

        return self._run(session, "CREATE_FILE", file_name, op)

    def read_file(self, session_id, file_name):
        """Return the content of a file visible to the session user."""
        session = self._require_session(session_id)

        def op(ctx):
            user = session["username"]
            owner = self._resolve(user, file_name, self.storage.file_index())
            if owner is None:
                raise FileSystemError("File not found.", 404)
            file_id = file_id_for(owner, file_name)
            level = permissions.get_level(file_id)
            ctx["target"], ctx["level"] = file_id, level
            permissions.enforce(user, owner, file_id, level, "READ")
            lock = FileLock(file_id, paths.TEMP_DIR, self._lock_timeout)
            repair = lock.acquire()
            try:
                content, _states, _repaired = self.storage.synchronize(
                    owner, file_id, self._checksum(file_id), repair=repair
                )
            finally:
                if repair:
                    lock.release()
            if content is None:
                raise FileSystemError("File is unavailable: no readable replica found.", 503)
            return content

        return self._run(session, "READ_FILE", file_name, op)

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        size = len(content.encode("utf-8"))
        max_kb = int(self.system_config["max_file_size_kb"])
        if size > max_kb * BYTES_PER_KB:
            raise FileSystemError(f"File exceeds the maximum size of {max_kb}KB.", 413)

        def op(ctx):
            user = session["username"]
            owner = self._resolve(user, file_name, self.storage.file_index())
            if owner is None:
                raise FileSystemError("File not found.", 404)
            file_id = file_id_for(owner, file_name)
            level = permissions.get_level(file_id)
            ctx["target"], ctx["level"] = file_id, level
            permissions.enforce(user, owner, file_id, level, "WRITE")
            lock = self._acquire(file_id)
            try:
                self._check_disk(size * len(self.storage.server_ids))
                self.storage.write_replicas(owner, file_id, content)
                permissions.update_entry(
                    file_id,
                    owner,
                    {
                        "checksum": checksum_of(content),
                        "size": size,
                        "modified": op_log.now_text(),
                    },
                )
            finally:
                lock.release()
            return "File written successfully."

        return self._run(session, "WRITE_FILE", file_name, op)

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)

        def op(ctx):
            user = session["username"]
            owner = self._resolve(user, file_name, self.storage.file_index())
            if owner is None:
                raise FileSystemError("File not found.", 404)
            file_id = file_id_for(owner, file_name)
            level = permissions.get_level(file_id)
            ctx["target"], ctx["level"] = file_id, level
            permissions.enforce(user, owner, file_id, level, "DELETE")
            lock = self._acquire(file_id)
            try:
                self.storage.delete_replicas(owner, file_id)
                permissions.delete_entry(file_id)
            finally:
                lock.release()
            return "File deleted successfully."

        return self._run(session, "DELETE_FILE", file_name, op)

    def search_files(self, session_id, keyword):
        """Return readable files whose name contains keyword (case-insensitive)."""
        session = self._require_session(session_id)

        def op(ctx):
            user = session["username"]
            matches = []
            needle = keyword.lower()
            for file_id, owner in sorted(self.storage.file_index().items()):
                name = file_id[len(owner) + 1:]
                if needle not in name.lower():
                    continue
                level = permissions.get_level(file_id)
                if permissions.is_allowed(user, owner, level, "READ"):
                    matches.append(
                        {"name": name, "owner": owner, "file_id": file_id, "permission": level}
                    )
            return matches

        return self._run(session, "SEARCH", keyword, op)

    def list_files(self, session_id, owner=None):
        """Return the files of a user with their replica distribution."""
        session = self._require_session(session_id)
        target_owner = owner or session["username"]

        def op(ctx):
            if target_owner not in config_store.load_users():
                raise FileSystemError(f"Unknown user: {target_owner}", 404)
            rows = []
            for file_id, file_owner in sorted(self.storage.file_index().items()):
                if file_owner != target_owner:
                    continue
                rows.append(
                    {
                        "name": file_id[len(file_owner) + 1:],
                        "owner": file_owner,
                        "file_id": file_id,
                        "permission": permissions.get_level(file_id),
                        "size": self.storage.file_size(file_owner, file_id),
                        "replicas": self.storage.replica_states(file_owner, file_id),
                    }
                )
            return rows

        return self._run(session, "LIST_FILES", target_owner, op)

    # ----- system operations -----
    def integrity_check(self):
        """Verify existence and content of every replica, repairing where
        possible. Returns a list of report lines."""
        index = self.storage.file_index()
        if not index:
            return ["No files found."]
        lines = []
        for file_id, owner in sorted(index.items()):
            lock = FileLock(file_id, paths.TEMP_DIR, self._lock_timeout)
            if not lock.acquire():
                lines.append(f"{file_id}: BUSY (being written by another process)")
                continue
            try:
                content, states, _repaired = self.storage.synchronize(
                    owner, file_id, self._checksum(file_id), repair=True
                )
            finally:
                lock.release()
            values = list(states.values())
            good = [v for v in values if v in ("OK", "REPAIRED")]
            if content is None or not good:
                status = "LOST"
            elif any(v in ("UNAVAILABLE", "MISSING", "CORRUPT") for v in values):
                status = "DEGRADED"
            elif "REPAIRED" in values:
                status = "RECOVERED"
            else:
                status = "CONSISTENT"
            replicas = ", ".join(f"{sid}={st}" for sid, st in sorted(states.items()))
            lines.append(f"{file_id}: {status} [{replicas}]")
        op_log.record("-", "INTEGRITY_CHECK", "all", "-", f"{len(index)} files checked")
        return lines

    def system_status(self):
        """Return active clients, storage server health and file distribution."""
        index = self.storage.file_index()
        files = []
        for file_id, owner in sorted(index.items()):
            states = self.storage.replica_states(owner, file_id)
            locations = [sid for sid in self.storage.server_ids if states.get(sid) == "OK"]
            files.append({"file_id": file_id, "owner": owner, "locations": locations})
        return {
            "clients": self.sessions.online_sessions(),
            "servers": self.storage.health_report(),
            "files": files,
        }

    def init_system(self):
        config_store.ensure_layout()

    def cleanup_system(self):
        """Delete user data in servers/, clients/ and logs/ while keeping config/."""
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                full = os.path.join(directory, name)
                if os.path.isdir(full) and not os.path.islink(full):
                    shutil.rmtree(full, ignore_errors=True)
                else:
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        config_store.ensure_layout()
