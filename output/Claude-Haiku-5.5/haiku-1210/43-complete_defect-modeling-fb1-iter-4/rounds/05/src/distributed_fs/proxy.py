"""Proxy server: session handling, permission checks, locking, replication and recovery."""
import os
import re
import shutil

from distributed_fs import oplog, opqueue, paths, permissions, sessions, storage
from distributed_fs.config import authenticate, ensure_layout, load_system_config
from distributed_fs.errors import FSError
from distributed_fs.locks import resource_lock

NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
WRITE_BUSY_MESSAGE = "File is being written by another process. Please retry later."
SERVERS = paths.STORAGE_SERVERS


def validate_file_name(file_name):
    if (not isinstance(file_name, str) or not NAME_PATTERN.match(file_name)
            or file_name in (".", "..") or file_name.endswith(".tmp")):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")


def _clear_directory(root):
    os.makedirs(root, exist_ok=True)
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass


class Proxy:
    """Central coordinator. Client processes call these methods."""

    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.max_client_count = int(self.system_config["max_client_count"])
        self.timeout_seconds = int(self.system_config["operation_timeout_seconds"])
        self.max_file_size = int(self.system_config["max_file_size_bytes"])
        storage.ensure_server_dirs()

    # ----- helpers -------------------------------------------------------
    def _current_user(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        record = sessions.get_session(session_id)
        if record is None:
            raise FSError("Please login first.")
        return record["username"]

    def _read_user(self, session_id):
        """User for read access. Unknown sessions read anonymously (non-private files only)."""
        if not session_id:
            return None
        record = sessions.get_session(session_id)
        return record["username"] if record else None

    def _write_lock(self, file_id):
        return resource_lock(file_id, wait_seconds=0.0, timeout_seconds=self.timeout_seconds,
                             busy_message=WRITE_BUSY_MESSAGE)

    def _verify(self, username, file_name, owner, file_id, operation, op_label):
        """Permission verification; logs the verification result and raises when denied."""
        level = permissions.get_permission(file_id)
        if permissions.check_access(username, owner, level, operation):
            return level
        oplog.log_operation(username, op_label, file_name, level, "DENIED", "FAILED")
        raise FSError("Permission denied.")

    def _resolve(self, username, file_name):
        found = storage.find_file(file_name, username)
        if found is None:
            raise FSError("File not found.")
        return found

    def _replicate(self, owner, file_id, content):
        written = [s for s in SERVERS if storage.write_replica(s, owner, file_id, content)]
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _read_with_recovery(self, owner, file_id):
        contents = {}
        for server in SERVERS:
            content = storage.read_replica(server, owner, file_id)
            if content is not None:
                contents[server] = content
        if not contents:
            raise FSError("File is unavailable: no healthy replica found.")
        primary = next(s for s in SERVERS if s in contents)
        content = contents[primary]
        for server in SERVERS:
            if server not in contents and storage.server_online(server):
                if storage.write_replica(server, owner, file_id, content):
                    oplog.log_operation("system", "RECOVER_REPLICA", file_id, "-", "-",
                                        f"RECOVERED_TO_{server}")
        return content

    # ----- session management --------------------------------------------
    def login(self, username, password):
        client_id = paths.client_id_for_process()
        try:
            authenticate(username, password)
            session_id = sessions.add_session(username, client_id, self.max_client_count)
        except FSError:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "-", "-", "FAILED")
            raise
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        record = sessions.get_session(session_id)
        if record is None:
            raise FSError("Please login first.")
        sessions.remove_session(session_id)
        oplog.log_operation(record["username"], "LOGOUT", "-", "-", "-", "SUCCESS")

    # ----- file operations -------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        username = self._current_user(session_id)
        validate_file_name(file_name)
        if permission not in permissions.LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = f"{username}_{file_name}"
        with self._write_lock(file_id):
            if storage.file_exists(username, file_id):
                raise FSError("File already exists.")
            op = opqueue.enqueue(paths.client_id_for_process(), "CREATE_FILE", file_id,
                                 {"permission": permission})
            status = "failed"
            try:
                self._replicate(username, file_id, "")
                permissions.set_permission(file_id, permission)
                status = "done"
            finally:
                opqueue.complete(op, status)
        oplog.log_operation(username, "CREATE_FILE", file_name, permission, "GRANTED", "SUCCESS")

    def read_file(self, session_id, file_name):
        username = self._read_user(session_id)
        validate_file_name(file_name)
        owner, file_id = self._resolve(username, file_name)
        level = self._verify(username, file_name, owner, file_id, "read", "READ_FILE")
        content = self._read_with_recovery(owner, file_id)
        oplog.log_operation(username or "anonymous", "READ_FILE", file_name, level,
                            "GRANTED", "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        username = self._current_user(session_id)
        validate_file_name(file_name)
        if content is None:
            content = ""
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File content exceeds the 500KB limit.")
        owner, file_id = self._resolve(username, file_name)
        level = self._verify(username, file_name, owner, file_id, "write", "WRITE_FILE")
        with self._write_lock(file_id):
            op = opqueue.enqueue(paths.client_id_for_process(), "WRITE_FILE", file_id,
                                 {"size_bytes": size})
            status = "failed"
            try:
                self._replicate(owner, file_id, content)
                status = "done"
            finally:
                opqueue.complete(op, status)
        oplog.log_operation(username, "WRITE_FILE", file_name, level, "GRANTED", "SUCCESS")

    def delete_file(self, session_id, file_name):
        username = self._current_user(session_id)
        validate_file_name(file_name)
        owner, file_id = self._resolve(username, file_name)
        level = self._verify(username, file_name, owner, file_id, "delete", "DELETE_FILE")
        with self._write_lock(file_id):
            op = opqueue.enqueue(paths.client_id_for_process(), "DELETE_FILE", file_id)
            status = "failed"
            try:
                for server in SERVERS:
                    storage.delete_replica(server, owner, file_id)
                permissions.remove_permission(file_id)
                status = "done"
            finally:
                opqueue.complete(op, status)
        oplog.log_operation(username, "DELETE_FILE", file_name, level, "GRANTED", "SUCCESS")

    def search(self, session_id, keyword):
        username = self._current_user(session_id)
        if not keyword:
            raise FSError("Usage: search <keyword>")
        results = []
        for file_id, owner in sorted(storage.all_files().items()):
            name = storage.file_name_of(file_id, owner)
            if keyword.lower() in name.lower():
                info = storage.describe(file_id, owner)
                results.append({
                    "file_name": name,
                    "owner": owner,
                    "permission": permissions.get_permission(file_id),
                    "locations": [s for s in SERVERS if info["replicas"].get(s) == "ok"],
                })
        oplog.log_operation(username, "SEARCH_FILE", keyword, "-", "-", "SUCCESS")
        return results

    def list_files(self, session_id, target_user=None):
        username = self._current_user(session_id)
        target = target_user or username
        rows = []
        for file_id, owner in sorted(storage.all_files().items()):
            if owner != target:
                continue
            info = storage.describe(file_id, owner)
            rows.append({
                "file_name": storage.file_name_of(file_id, owner),
                "owner": owner,
                "permission": permissions.get_permission(file_id),
                "replicas": info["replicas"],
                "state": info["state"],
            })
        return rows

    # ----- system management ----------------------------------------------
    def integrity_check(self):
        results = []
        for file_id, owner in sorted(storage.all_files().items()):
            info = storage.describe(file_id, owner)
            state_before = info["state"]
            contents = info["contents"]
            action = "none"
            if state_before == "lost":
                action = "no replica available"
            elif state_before in ("degraded", "inconsistent"):
                primary = next(s for s in SERVERS if s in contents)
                reference = contents[primary]
                repaired = []
                for server in SERVERS:
                    if storage.server_online(server) and contents.get(server) != reference:
                        if storage.write_replica(server, owner, file_id, reference):
                            repaired.append(server)
                if repaired:
                    action = f"synchronized {', '.join(repaired)} from {primary}"
                else:
                    action = "replica unavailable, no repair possible"
            final = storage.describe(file_id, owner)
            results.append({
                "file_name": storage.file_name_of(file_id, owner),
                "owner": owner,
                "state_before": state_before,
                "state": final["state"],
                "replicas": final["replicas"],
                "action": action,
            })
        return results

    def status(self):
        return {
            "active_clients": sessions.list_sessions(),
            "servers": {s: ("online" if storage.server_online(s) else "offline") for s in SERVERS},
            "distribution": {s: storage.files_on_server(s) for s in SERVERS},
        }

    def config(self):
        return load_system_config()

    def init_system(self):
        ensure_layout()
        storage.ensure_server_dirs()

    def cleanup(self):
        for root in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(root)
        ensure_layout()
        storage.ensure_server_dirs()
        oplog.log_operation("system", "CLEANUP", "-", "-", "-", "SUCCESS")
