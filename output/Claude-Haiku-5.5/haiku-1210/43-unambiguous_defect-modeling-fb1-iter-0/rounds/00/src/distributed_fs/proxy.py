"""Proxy tier: authentication, permissions, concurrency control, replication
and logging. Clients talk to the storage tier only through this class."""
import os
import re
import shutil

from distributed_fs.config import ensure_default_configs, load_system_config, load_users
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock, release_locks_held_by
from distributed_fs.logger import OperationLogger
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.permissions import DEFAULT_LEVEL, LEVELS, PermissionStore, is_allowed
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
WRITE_BUSY_MESSAGE = "File is being written by another process, please retry later."
SYSTEM_USER = "system"


def validate_file_name(name):
    if not isinstance(name, str) or not NAME_PATTERN.match(name) or name.endswith(".tmp"):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")


class Proxy:
    def __init__(self):
        ensure_default_configs()
        self.system_config = load_system_config()
        self.operation_timeout = self.system_config["operation_timeout"]
        self.logger = OperationLogger()
        self.sessions = SessionManager(self.system_config["max_clients"], self.operation_timeout)
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.permissions = PermissionStore(self.operation_timeout)
        self.queue = OperationQueue()

    # ------------------------------------------------------------------ session
    def login(self, username, password):
        users = load_users()
        if username not in users or users[username] != password:
            self.logger.log(username, "LOGIN_FAILED", "-", "-", "FAILED")
            raise FSError("Invalid username or password.")
        try:
            entry = self.sessions.open_session(username)
        except FSError:
            self.logger.log(username, "LOGIN_FAILED", "-", "-", "MAX_CLIENTS_REACHED")
            raise
        self.logger.log(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return entry["session_id"]

    def logout(self, session_id):
        entry = self.sessions.close_session(session_id)
        if entry is None:
            return False
        release_locks_held_by(entry.get("pid"))
        self.logger.log(entry.get("username"), "LOGOUT", "-", "-", "SUCCESS")
        return True

    def require_session(self, session_id):
        entry = self.sessions.get_session(session_id) if session_id else None
        if entry is None or entry.get("login_status") != "online":
            raise FSError("Please login first.")
        return entry

    # ---------------------------------------------------------- access helpers
    def _resolve(self, username, file_name):
        """Map a file name to (owner, file_id): own file first, then others."""
        validate_file_name(file_name)
        files = self.storage.list_files()
        own_id = f"{username}_{file_name}"
        if own_id in files and files[own_id]["owner"] == username:
            return username, own_id
        candidates = sorted(
            fid for fid, info in files.items() if fid == f"{info['owner']}_{file_name}"
        )
        if candidates:
            fid = candidates[0]
            return files[fid]["owner"], fid
        raise FSError("File not found.")

    def _authorize(self, username, file_name, operation):
        owner, file_id = self._resolve(username, file_name)
        level = self.permissions.get(file_id)
        granted = is_allowed(level, owner == username, operation)
        self.logger.log(
            username,
            "PERMISSION_CHECK",
            file_id,
            level,
            ("GRANTED" if granted else "DENIED") + f" ({operation})",
        )
        if not granted:
            raise FSError("Permission denied.")
        return owner, file_id, level

    def check_access(self, session_id, file_name, operation, cache_hit=False):
        """Verify access before a cached operation; returns the file id."""
        entry = self.require_session(session_id)
        username = entry["username"]
        owner, file_id, level = self._authorize(username, file_name, operation)
        if cache_hit:
            self.logger.log(username, "CACHE_HIT", file_id, level, "SUCCESS")
        return file_id

    def _mutate(self, entry, operation_type, file_id, action):
        lock = FileLock(f"file_{file_id}", stale_after=self.operation_timeout)
        if not lock.acquire():
            raise FSError(WRITE_BUSY_MESSAGE)
        queue_path = self.queue.enqueue(entry["client_id"], operation_type, file_id)
        try:
            result = action()
        except FSError as exc:
            self.queue.complete(queue_path, "failed", exc.message)
            raise
        finally:
            lock.release()
        self.queue.complete(queue_path, "completed", "OK")
        return result

    def _heal(self, owner, file_id):
        """Repair missing replicas when the file lock is free."""
        lock = FileLock(f"file_{file_id}", stale_after=self.operation_timeout)
        if not lock.acquire():
            return
        try:
            repaired = self.storage.repair(owner, file_id)
        finally:
            lock.release()
        if repaired:
            self.logger.log(
                SYSTEM_USER, "RECOVER_REPLICA", file_id, "-",
                f"RECOVERED on {', '.join(repaired)}",
            )

    def recover_all(self):
        for file_id, info in sorted(self.storage.list_files().items()):
            self._heal(info["owner"], file_id)

    def _describe(self, file_id, info, perms):
        owner = info["owner"]
        return {
            "file_id": file_id,
            "owner": owner,
            "name": file_id[len(owner) + 1:],
            "permission": perms.get(file_id, DEFAULT_LEVEL),
            "locations": list(info["servers"]),
        }

    # --------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        entry = self.require_session(session_id)
        username = entry["username"]
        validate_file_name(file_name)
        if permission not in LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")
        file_id = f"{username}_{file_name}"

        def action():
            if self.storage.exists(username, file_id):
                raise FSError("File already exists.")
            self.storage.write_replicas(username, file_id, "")
            self.permissions.set(file_id, permission)

        try:
            self._mutate(entry, "CREATE_FILE", file_id, action)
        except FSError as exc:
            self.logger.log(username, "CREATE_FILE", file_id, permission, f"FAILED: {exc.message}")
            raise
        self.logger.log(username, "CREATE_FILE", file_id, permission, "SUCCESS")

    def read_file(self, session_id, file_name):
        entry = self.require_session(session_id)
        username = entry["username"]
        owner, file_id, level = self._authorize(username, file_name, "read")
        content = self.storage.read_content(owner, file_id)
        if content is None:
            self.logger.log(username, "READ_FILE", file_id, level, "FAILED: no replica available")
            raise FSError("File content is unavailable: no healthy replica found.")
        self._heal(owner, file_id)
        self.logger.log(username, "READ_FILE", file_id, level, "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        entry = self.require_session(session_id)
        username = entry["username"]
        if not isinstance(content, str):
            content = str(content)
        max_size = self.system_config["max_file_size"]
        if len(content.encode("utf-8")) > max_size:
            raise FSError(f"File exceeds the {max_size // 1024}KB size limit.")
        owner, file_id, level = self._authorize(username, file_name, "write")
        try:
            self._mutate(
                entry, "WRITE_FILE", file_id,
                lambda: self.storage.write_replicas(owner, file_id, content),
            )
        except FSError as exc:
            self.logger.log(username, "WRITE_FILE", file_id, level, f"FAILED: {exc.message}")
            raise
        self.logger.log(username, "WRITE_FILE", file_id, level, "SUCCESS")

    def delete_file(self, session_id, file_name):
        entry = self.require_session(session_id)
        username = entry["username"]
        owner, file_id, level = self._authorize(username, file_name, "delete")

        def action():
            if not self.storage.exists(owner, file_id):
                raise FSError("File not found.")
            self.storage.delete_replicas(owner, file_id)
            self.permissions.remove(file_id)

        try:
            self._mutate(entry, "DELETE_FILE", file_id, action)
        except FSError as exc:
            self.logger.log(username, "DELETE_FILE", file_id, level, f"FAILED: {exc.message}")
            raise
        self.logger.log(username, "DELETE_FILE", file_id, level, "SUCCESS")

    def search_files(self, session_id, keyword):
        entry = self.require_session(session_id)
        username = entry["username"]
        kw = (keyword or "").lower()
        files = self.storage.list_files()
        perms = self.permissions.load()
        results = []
        for file_id, info in sorted(files.items()):
            owner = info["owner"]
            name = file_id[len(owner) + 1:]
            if kw not in name.lower():
                continue
            level = perms.get(file_id, DEFAULT_LEVEL)
            if not is_allowed(level, owner == username, "read"):
                continue
            results.append(self._describe(file_id, info, perms))
        self.logger.log(username, "SEARCH_FILES", keyword, "-", f"SUCCESS ({len(results)} found)")
        return results

    def list_files(self, session_id, target_user=None):
        entry = self.require_session(session_id)
        username = entry["username"]
        target = target_user or username
        if target not in load_users():
            raise FSError(f"Unknown user: {target}.")
        files = self.storage.list_files()
        perms = self.permissions.load()
        results = []
        for file_id, info in sorted(files.items()):
            if info["owner"] != target:
                continue
            level = perms.get(file_id, DEFAULT_LEVEL)
            if is_allowed(level, info["owner"] == username, "read"):
                results.append(self._describe(file_id, info, perms))
        self.logger.log(username, "LIST_FILES", target, "-", f"SUCCESS ({len(results)} visible)")
        return results

    # --------------------------------------------------------- system services
    def integrity_check(self):
        report = []
        for file_id, info in sorted(self.storage.list_files().items()):
            owner = info["owner"]
            states = self.storage.replica_states(owner, file_id)
            contents = self.storage.contents_by_server(owner, file_id)
            ok_count = sum(1 for v in states.values() if v == "ok")
            if ok_count == 0:
                consistency = "LOST"
            elif any(v != "ok" for v in states.values()):
                consistency = "DEGRADED"
            elif len(set(contents.values())) > 1:
                consistency = "INCONSISTENT"
            else:
                consistency = "CONSISTENT"
            report.append({
                "file_id": file_id,
                "owner": owner,
                "replicas": states,
                "consistency": consistency,
            })
        self.logger.log(SYSTEM_USER, "INTEGRITY_CHECK", "-", "-", f"SUCCESS ({len(report)} files)")
        return report

    def status(self):
        self.recover_all()
        files = self.storage.list_files()
        perms = self.permissions.load()
        health = self.storage.health_map()
        servers = {
            name: {
                "health": health[name],
                "file_count": sum(1 for info in files.values() if name in info["servers"]),
            }
            for name in self.storage.server_names
        }
        return {
            "active_clients": self.sessions.active_sessions(),
            "servers": servers,
            "files": [self._describe(fid, info, perms) for fid, info in sorted(files.items())],
        }

    def config_info(self):
        cfg = load_system_config()
        return {
            "storage_server_count": len(cfg["storage_servers"]),
            "max_clients": cfg["max_clients"],
            "cache_size": cfg["cache_size"],
            "operation_timeout": cfg["operation_timeout"],
        }

    def init_system(self):
        ensure_default_configs()
        return True

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
        for root in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(root):
                continue
            for child in os.listdir(root):
                path = os.path.join(root, child)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_base_dirs()
        self.logger.log(SYSTEM_USER, "CLEANUP", "-", "-", "SUCCESS")
