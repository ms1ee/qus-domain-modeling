"""Proxy server: session handling, permission checks, concurrency control,
replication and the file operations exposed to clients."""
import os
import shutil
import time

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.opqueue import complete_operation, record_operation
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_dirs, server_dir
from distributed_fs.permission import MODES, check_access, get_mode, remove_mode, set_mode, verify_access
from distributed_fs.sessions import (
    current_client_id,
    get_session,
    list_online_sessions,
    login_session,
    logout_session,
)
from distributed_fs.settings import ensure_config, load_system_config, load_users
from distributed_fs.storage import (
    heal,
    inspect,
    load_index,
    locations,
    make_file_id,
    remove_replicas,
    replica_path,
    server_available,
    sha256_bytes,
    update_index,
    write_replicas,
)

BUSY_MESSAGE = "File is being written by another process, please retry later."
_INVALID_CHARS = ("/", "\\", "\x00")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_dirs()
        ensure_config()
        self.system_config = load_system_config()

    # ------------------------------------------------------------ helpers
    def _timeout(self):
        return float(self.system_config.get("operation_timeout", 30))

    def _user(self, session_id):
        session = get_session(session_id)
        if session is None:
            raise FSError("Not logged in.")
        return session["username"]

    @staticmethod
    def _validate_name(file_name):
        if (not isinstance(file_name, str) or not file_name.strip()
                or file_name in (".", "..")
                or any(c in file_name for c in _INVALID_CHARS)):
            raise FSError("Invalid file name.")

    @staticmethod
    def _find_file(username, file_name):
        index = load_index()
        file_id = make_file_id(username, file_name)
        if file_id in index:
            return file_id, index[file_id]
        matches = sorted(k for k, e in index.items() if e.get("file_name") == file_name)
        if not matches:
            raise FSError("File not found.")
        return matches[0], index[matches[0]]

    def _run_queued(self, username, operation, target, func):
        """Record the request in the temp/ operation queue around func()."""
        path = record_operation(current_client_id(), username, operation, target)
        try:
            result = func()
        except Exception:
            complete_operation(path, "failed")
            raise
        complete_operation(path, "done")
        return result

    # ------------------------------------------------------------ sessions
    def login(self, username, password):
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "failed", {"client": current_client_id()})
            raise FSError("Invalid username or password.")
        max_clients = int(self.system_config.get("max_clients", 3))
        session_id = login_session(username, current_client_id(), max_clients)
        log_operation(username, "LOGIN_SUCCESS", "-", "success",
                      {"client": current_client_id(), "session": session_id})
        return session_id

    def logout(self, session_id):
        session = get_session(session_id)
        if session is None:
            raise FSError("Not logged in.")
        logout_session(session_id)
        log_operation(session["username"], "LOGOUT", "-", "success", {"client": session["client_id"]})
        return "Logged out successfully."

    # ------------------------------------------------------------ file ops
    def create_file(self, session_id, file_name, permission="private"):
        user = self._user(session_id)
        self._validate_name(file_name)
        if permission not in MODES:
            raise FSError("Invalid permission level. Use full, writable, readonly or private.")
        file_id = make_file_id(user, file_name)

        def op():
            lock = FileLock(f"file_{file_id}", self._timeout())
            if not lock.try_acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                if file_id in load_index():
                    raise FSError("File already exists.")
                servers = list(self.system_config["storage_servers"])
                if not write_replicas(file_id, user, b"", servers):
                    raise FSError("No storage server available.")
                entry = {
                    "file_id": file_id,
                    "owner": user,
                    "file_name": file_name,
                    "size": 0,
                    "sha256": sha256_bytes(b""),
                    "created": _now(),
                    "replicas": servers,
                }

                def mutate(index):
                    index[file_id] = entry

                update_index(mutate)
            finally:
                lock.release()
            set_mode(file_id, permission)
            log_operation(user, "CREATE_FILE", file_id, "success",
                          {"permission": permission, "client": current_client_id()})
            return "File created successfully."

        return self._run_queued(user, "CREATE_FILE", file_id, op)

    def read_file(self, session_id, file_name):
        user = self._user(session_id)

        def op():
            file_id, entry = self._find_file(user, file_name)
            mode = get_mode(file_id)
            if not verify_access(user, entry["owner"], file_id, mode, "read"):
                raise FSError("Permission denied.")
            data, recovered, _ = heal(file_id, entry)
            if data is None:
                raise FSError("No intact replica available.")
            log_operation(user, "READ_FILE", file_id, "success",
                          {"recovered": ",".join(recovered) or "none", "client": current_client_id()})
            return data.decode("utf-8", errors="replace")

        return self._run_queued(user, "READ_FILE", file_name, op)

    def write_file(self, session_id, file_name, content):
        user = self._user(session_id)
        self._validate_name(file_name)

        def op():
            file_id, entry = self._find_file(user, file_name)
            mode = get_mode(file_id)
            if not verify_access(user, entry["owner"], file_id, mode, "write"):
                raise FSError("Permission denied.")
            data = str(content).encode("utf-8")
            if len(data) > int(self.system_config.get("max_file_size", 500 * 1024)):
                raise FSError("File size exceeds the limit.")
            lock = FileLock(f"file_{file_id}", self._timeout())
            if not lock.try_acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                if not write_replicas(file_id, entry["owner"], data, entry["replicas"]):
                    raise FSError("No storage server available.")

                def mutate(index):
                    current = index.get(file_id)
                    if current is not None:
                        current["sha256"] = sha256_bytes(data)
                        current["size"] = len(data)
                        current["updated"] = _now()

                update_index(mutate)
            finally:
                lock.release()
            log_operation(user, "WRITE_FILE", file_id, "success",
                          {"size": len(data), "client": current_client_id()})
            return "File written successfully."

        return self._run_queued(user, "WRITE_FILE", file_name, op)

    def delete_file(self, session_id, file_name):
        user = self._user(session_id)

        def op():
            file_id, entry = self._find_file(user, file_name)
            mode = get_mode(file_id)
            if not verify_access(user, entry["owner"], file_id, mode, "delete"):
                raise FSError("Permission denied.")
            lock = FileLock(f"file_{file_id}", self._timeout())
            if not lock.try_acquire():
                raise FSError(BUSY_MESSAGE)
            try:
                remove_replicas(file_id, entry)

                def mutate(index):
                    index.pop(file_id, None)

                update_index(mutate)
                remove_mode(file_id)
            finally:
                lock.release()
            log_operation(user, "DELETE_FILE", file_id, "success", {"client": current_client_id()})
            return "File deleted successfully."

        return self._run_queued(user, "DELETE_FILE", file_name, op)

    def search(self, session_id, keyword):
        user = self._user(session_id)

        def op():
            kw = str(keyword).lower()
            results = []
            index = load_index()
            for file_id in sorted(index):
                entry = index[file_id]
                if kw not in entry.get("file_name", "").lower():
                    continue
                mode = get_mode(file_id)
                results.append({
                    "file_id": file_id,
                    "file_name": entry["file_name"],
                    "owner": entry["owner"],
                    "permission": mode,
                    "readable": check_access(user, entry["owner"], mode, "read"),
                    "locations": locations(file_id, entry),
                })
            log_operation(user, "SEARCH_FILES", keyword, "success", {"matches": len(results)})
            return results

        return self._run_queued(user, "SEARCH_FILES", keyword, op)

    def list_files(self, session_id, owner=None):
        user = self._user(session_id)
        target = owner or user

        def op():
            result = []
            index = load_index()
            for file_id in sorted(index):
                entry = index[file_id]
                if entry.get("owner") != target:
                    continue
                result.append({
                    "file_id": file_id,
                    "file_name": entry["file_name"],
                    "owner": entry["owner"],
                    "permission": get_mode(file_id),
                    "size": entry.get("size", 0),
                    "replicas": inspect(file_id, entry),
                })
            return result

        return self._run_queued(user, "LIST_FILES", target, op)

    def integrity_check(self, session_id):
        user = self._user(session_id)

        def op():
            report = []
            index = load_index()
            for file_id in sorted(index):
                entry = index[file_id]
                before = inspect(file_id, entry)
                recovered = []
                if any(state != "ok" for state in before.values()):
                    _, recovered, _ = heal(file_id, entry)
                after = inspect(file_id, entry)
                report.append({
                    "file_id": file_id,
                    "file_name": entry["file_name"],
                    "owner": entry["owner"],
                    "exists": any(state in ("ok", "corrupt") for state in before.values()),
                    "content_ok": any(state == "ok" for state in after.values()),
                    "consistent": bool(after) and all(state == "ok" for state in after.values()),
                    "replicas": after,
                    "recovered": recovered,
                })
            log_operation(user, "INTEGRITY_CHECK", "-", "success", {"files": len(report)})
            return report

        return self._run_queued(user, "INTEGRITY_CHECK", "-", op)

    # ------------------------------------------------------------ system
    def status_report(self):
        clients = list_online_sessions()
        index = load_index()
        servers = []
        for name in self.system_config["storage_servers"]:
            count = 0
            for file_id, entry in index.items():
                if name in entry.get("replicas", []) and os.path.isfile(
                        replica_path(name, entry["owner"], file_id)):
                    count += 1
            servers.append({
                "name": name,
                "available": server_available(name),
                "files": count,
                "path": server_dir(name),
            })
        files = []
        for file_id in sorted(index):
            entry = index[file_id]
            files.append({
                "file_id": file_id,
                "owner": entry["owner"],
                "file_name": entry["file_name"],
                "replicas": inspect(file_id, entry),
            })
        return {"clients": clients, "servers": servers, "files": files}

    def get_config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_dirs()
        ensure_config()
        self.system_config = load_system_config()
        return "System initialized."

    def cleanup(self):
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
        ensure_dirs()
        return "System cleaned up. Configuration files preserved."
