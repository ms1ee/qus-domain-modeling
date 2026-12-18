"""Proxy server: the single entry point for all file operations."""
import os
import shutil
import time

from distributed_fs import access, settings, sessions, storage
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, TEMP_DIR

BUSY_MESSAGE = "File is being written by another process. Please retry later."
PERMISSION_MESSAGE = "Permission denied."
READ_WAIT = 5.0
WRITE_WAIT = 1.0
QUEUE_LIMIT = 100
QUEUE_WAIT = 5.0
INVALID_CHARS = set('/\\:*?"<>|')


def _validate_name(name):
    if (
        not name
        or name in (".", "..")
        or name.startswith(".")
        or name.endswith(".tmp")
        or len(name) > 200
        or any(c in INVALID_CHARS for c in name)
    ):
        raise FSError("Invalid file name.")
    return name


class Proxy:
    """Proxy server coordinating sessions, permissions, storage and concurrency."""

    def __init__(self):
        settings.ensure_layout()
        self.system_config = settings.load_system_config()

    # ----- helpers -------------------------------------------------------

    def _timeout(self):
        return float(self.system_config.get("operation_timeout", 60))

    def _max_size(self):
        return int(self.system_config.get("max_file_size", 512000))

    def _user(self, session_id):
        user = sessions.get_username(session_id)
        if user is None:
            raise FSError("Not logged in. Use: login <username> <password>")
        return user

    def _resolve(self, user, file_name):
        """Find a file: the current user's first, then another user's of that name."""
        _validate_name(file_name)
        candidates = [user] + [o for o in storage.list_owners() if o != user]
        for owner in candidates:
            file_id = f"{owner}_{file_name}"
            if storage.file_exists(owner, file_id):
                return owner, file_id
        raise FSError("File not found.")

    def _locked(self, file_id, shared, wait, action):
        lock = FileLock(file_id, shared=shared, timeout=wait, stale_after=self._timeout())
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        try:
            return action()
        finally:
            lock.release()

    def _enqueue(self, file_id, user, operation):
        """Record the request in the operation queue file temp/queue_<file>.json."""
        queue_path = os.path.join(TEMP_DIR, f"queue_{file_id}.json")
        lock = FileLock(f"queue_{file_id}", timeout=QUEUE_WAIT, stale_after=self._timeout())
        if not lock.acquire():
            return
        try:
            entries = read_json(queue_path, [])
            if not isinstance(entries, list):
                entries = []
            entries.append({
                "client_id": f"client_{os.getpid()}",
                "user": user,
                "timestamp": time.time(),
                "operation": operation,
            })
            write_json(queue_path, entries[-QUEUE_LIMIT:])
        finally:
            lock.release()

    # ----- session management -------------------------------------------

    def login(self, username, password):
        """Authenticate a user and create a session. Returns the session id."""
        users = settings.load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", None, "failure", detail="invalid credentials")
            raise FSError("Invalid username or password.")
        max_clients = int(self.system_config.get("max_clients", 3))
        session_id = sessions.create_session(username, max_clients)
        log_operation(username, "LOGIN_SUCCESS", None, "success", detail=f"session={session_id}")
        return session_id

    def logout(self, session_id):
        """End a session."""
        user = sessions.get_username(session_id)
        if user is None:
            return
        sessions.remove_session(session_id)
        log_operation(user, "LOGOUT", None, "success")

    # ----- file operations ----------------------------------------------

    def create_file(self, session_id, file_name, permission):
        """Create an empty file owned by the current user."""
        user = self._user(session_id)
        _validate_name(file_name)
        level = access.normalize_level(permission)
        if level is None:
            log_operation(user, "CREATE_FILE", file_name, "failure", detail="invalid permission")
            raise FSError("Invalid permission level. Use writable, readonly, private or shared.")
        file_id = f"{user}_{file_name}"

        def _create():
            if storage.file_exists(user, file_id):
                raise FSError("File already exists.")
            storage.write_replicas(user, file_id, b"")
            access.set_permission(file_id, level)

        self._locked(file_id, False, WRITE_WAIT, _create)
        log_operation(user, "CREATE_FILE", file_id, "success", permission=level)

    def read_file(self, session_id, file_name):
        """Return the content of a file, checking permissions and repairing replicas."""
        user = self._user(session_id)
        owner, file_id = self._resolve(user, file_name)
        level = access.get_permission(file_id)
        if not access.check_access(user, owner, file_id, "read", "READ_FILE"):
            log_operation(user, "READ_FILE", file_id, "failure", permission=level, detail="permission denied")
            raise FSError(PERMISSION_MESSAGE)

        status, contents = self._locked(
            file_id, True, READ_WAIT, lambda: storage.inspect(owner, file_id)
        )
        if not contents:
            log_operation(user, "READ_FILE", file_id, "failure", permission=level, detail="no replica")
            raise FSError("File data is unavailable on all storage servers.")

        if any(state != "OK" for state in status.values()):
            try:
                repaired = self._locked(
                    file_id, False, WRITE_WAIT,
                    lambda: storage.repair(owner, file_id, status, contents),
                )
            except FSError:
                repaired = []
            if repaired:
                log_operation(user, "RECOVER_REPLICA", file_id, "success",
                              detail="servers=" + ",".join(repaired))

        content = next(iter(contents.values())).decode("utf-8", errors="replace")
        log_operation(user, "READ_FILE", file_id, "success", permission=level)
        return content

    def write_file(self, session_id, file_name, content):
        """Replace the content of a file on all replicas."""
        user = self._user(session_id)
        data = str(content).encode("utf-8")
        if len(data) > self._max_size():
            raise FSError("File size exceeds 500KB limit.")
        owner, file_id = self._resolve(user, file_name)
        level = access.get_permission(file_id)
        if not access.check_access(user, owner, file_id, "write", "WRITE_FILE"):
            log_operation(user, "WRITE_FILE", file_id, "failure", permission=level, detail="permission denied")
            raise FSError(PERMISSION_MESSAGE)
        self._locked(file_id, False, WRITE_WAIT, lambda: storage.write_replicas(owner, file_id, data))
        self._enqueue(file_id, user, "WRITE_FILE")
        log_operation(user, "WRITE_FILE", file_id, "success", permission=level)

    def delete_file(self, session_id, file_name):
        """Delete a file from all replicas."""
        user = self._user(session_id)
        owner, file_id = self._resolve(user, file_name)
        level = access.get_permission(file_id)
        if not access.check_access(user, owner, file_id, "delete", "DELETE_FILE"):
            log_operation(user, "DELETE_FILE", file_id, "failure", permission=level, detail="permission denied")
            raise FSError(PERMISSION_MESSAGE)

        def _delete():
            storage.delete_replicas(owner, file_id)
            access.remove_permission(file_id)

        self._locked(file_id, False, WRITE_WAIT, _delete)
        self._enqueue(file_id, user, "DELETE_FILE")
        log_operation(user, "DELETE_FILE", file_id, "success", permission=level)

    def search(self, session_id, keyword):
        """Search file names across all storage servers."""
        user = self._user(session_id)
        needle = str(keyword).lower()
        results = []
        for owner in storage.list_owners():
            for file_id in storage.list_owner_files(owner):
                name = file_id[len(owner) + 1:]
                if needle not in name.lower():
                    continue
                if not access.can_access(user, owner, file_id, "read"):
                    continue
                results.append({
                    "owner": owner,
                    "name": name,
                    "file_id": file_id,
                    "servers": [s for s, st in storage.replica_status(owner, file_id).items() if st == "OK"],
                })
        log_operation(user, "SEARCH_FILE", needle, "success", detail=f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        """List files of a user with their permissions and replica distribution."""
        user = self._user(session_id)
        target = owner or user
        owners = storage.list_owners()
        if target != user and target not in owners:
            return []
        files = []
        for file_id in storage.list_owner_files(target):
            if target != user and not access.can_access(user, target, file_id, "read"):
                continue
            files.append({
                "name": file_id[len(target) + 1:],
                "file_id": file_id,
                "owner": target,
                "permission": access.get_permission(file_id),
                "size": storage.file_size(target, file_id),
                "replicas": storage.replica_status(target, file_id),
            })
        log_operation(user, "LIST_FILES", target, "success", detail=f"files={len(files)}")
        return files

    # ----- system operations --------------------------------------------

    def integrity(self):
        """Verify existence and content of every replica of every file."""
        lines = []
        for owner in storage.list_owners():
            for file_id in storage.list_owner_files(owner):
                try:
                    info = self._locked(
                        file_id, False, WRITE_WAIT,
                        lambda o=owner, f=file_id: storage.verify_file(o, f),
                    )
                except FSError:
                    lines.append(f"{file_id}: BUSY (being written by another process)")
                    continue
                parts = ", ".join(f"{s}={st}" for s, st in info["status"].items())
                verdict = "CONSISTENT" if info["consistent"] else "INCONSISTENT"
                extra = f" (recovered: {', '.join(info['repaired'])})" if info["repaired"] else ""
                lines.append(f"{file_id}: {parts} -> {verdict}{extra}")
        log_operation("system", "INTEGRITY_CHECK", None, "success", detail=f"files={len(lines)}")
        return lines

    def status(self):
        """Return session count, storage server status and file distribution."""
        servers = {s: ("ONLINE" if storage.is_healthy(s) else "OFFLINE") for s in storage.server_names()}
        distribution = {}
        for owner in storage.list_owners():
            for file_id in storage.list_owner_files(owner):
                distribution[file_id] = storage.replica_status(owner, file_id)
        return {
            "active_sessions": sessions.active_count(),
            "max_clients": int(self.system_config.get("max_clients", 3)),
            "servers": servers,
            "distribution": distribution,
        }

    def config(self):
        """Return the system configuration."""
        return dict(self.system_config)

    def init_system(self):
        """Create the directory structure and default configuration."""
        settings.ensure_layout()
        log_operation("system", "INIT", None, "success")

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        settings.ensure_layout()
        log_operation("system", "CLEANUP", None, "success")
