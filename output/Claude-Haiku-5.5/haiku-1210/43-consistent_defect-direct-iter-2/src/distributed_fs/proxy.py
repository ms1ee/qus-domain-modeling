"""Proxy server: authentication, permissions, locking, queueing and orchestration."""
import os
import re
import shutil
import time
import uuid

from distributed_fs import config_manager
from distributed_fs import logger
from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock, LockTimeout
from distributed_fs.paths import read_json, write_json
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager, sha256_bytes

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
PERMISSION_ALIASES = {
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
    "full": "full",
    "shared": "full",
}
READ_WAIT_SECONDS = 1.0
BUSY_MESSAGE = "File is being written by another process. Please retry later."
MAX_QUEUE_ENTRIES = 200


class Proxy:
    """Coordinates clients with the storage servers."""

    def __init__(self):
        paths.ensure_base_dirs()
        config_manager.ensure_default_config()
        self.system_config = config_manager.load_system_config()
        self.lock_timeout = float(self.system_config.get("operation_timeout", 60))
        self.max_file_size = int(self.system_config.get("max_file_size", 512000))
        self.sessions = SessionManager(int(self.system_config.get("max_clients", 3)))
        self.storage = StorageManager(self.system_config)
        self.storage.ensure_server_dirs()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
            raise DFSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")

    @staticmethod
    def _file_id(owner, file_name):
        return f"{owner}_{file_name}"

    @staticmethod
    def _normalize_permission(permission):
        level = PERMISSION_ALIASES.get(str(permission).lower())
        if level is None:
            raise DFSError("Invalid permission. Use writable, readonly, private or shared.")
        return level

    def _session(self, session_id):
        if not session_id:
            raise DFSError("Please login first.")
        info = self.sessions.get(session_id)
        if info is None:
            raise DFSError("Session is invalid or expired. Please login again.")
        return info.get("username"), info.get("client_id")

    def _file_lock(self, file_id, shared=False, wait=0.0):
        return FileLock(
            f"file_{file_id}",
            wait=wait,
            shared=shared,
            lock_timeout=self.lock_timeout,
            message=BUSY_MESSAGE,
        )

    def _level(self, file_id):
        entry = config_manager.get_permission(file_id)
        if entry is None:
            return "private"
        return entry.get("level", "private")

    @staticmethod
    def _allowed(username, op, owner, level):
        if username == owner:
            return True
        if level == "full":
            return True
        if level == "writable":
            return op in ("read", "write")
        if level == "readonly":
            return op == "read"
        return False

    def _check(self, username, op, file_id, owner, level):
        allowed = self._allowed(username, op, owner, level)
        logger.log_permission(username, op, file_id, level, allowed)
        if not allowed:
            raise DFSError("Permission denied.")

    def _resolve(self, username, file_name):
        """Map a file name to a file ID: own file first, otherwise another user's file."""
        self._validate_name(file_name)
        meta_all = self.storage.load_metadata()
        own = self._file_id(username, file_name)
        if own in meta_all:
            return own
        candidates = sorted(fid for fid, m in meta_all.items() if m.get("name") == file_name)
        if not candidates:
            raise DFSError(f"File not found: {file_name}")
        for fid in candidates:
            owner = meta_all[fid].get("owner")
            if self._allowed(username, "read", owner, self._level(fid)):
                return fid
        return candidates[0]

    # ------------------------------------------------------ operation queue
    @staticmethod
    def _queue_path(file_id):
        return os.path.join(paths.TEMP_DIR, f"queue_{file_id}.json")

    def _queue_mutate(self, file_id, mutate):
        try:
            with FileLock(f"queue_{file_id}", wait=5.0):
                path = self._queue_path(file_id)
                entries = read_json(path, [])
                if not isinstance(entries, list):
                    entries = []
                mutate(entries)
                entries = entries[-MAX_QUEUE_ENTRIES:]
                write_json(path, entries)
        except (DFSError, OSError):
            pass

    def _queue_add(self, file_id, client_id, op):
        qid = uuid.uuid4().hex
        record = {
            "id": qid,
            "client_id": client_id,
            "timestamp": time.time(),
            "operation": op,
            "status": "PENDING",
        }
        self._queue_mutate(file_id, lambda entries: entries.append(record))
        return qid

    def _queue_update(self, file_id, qid, status):
        def mutate(entries):
            for entry in entries:
                if entry.get("id") == qid:
                    entry["status"] = status
        self._queue_mutate(file_id, mutate)

    def _run_queued(self, username, client_id, file_id, op, action):
        """Record the request in the operation queue, run it and log the outcome.

        ``action`` returns a (result, details) tuple.
        """
        qid = self._queue_add(file_id, client_id, op)
        try:
            result, details = action()
        except Exception as exc:
            self._queue_update(file_id, qid, "FAILED")
            logger.log_event(username, op, file_id, "FAILED", str(exc))
            raise
        self._queue_update(file_id, qid, "COMPLETED")
        logger.log_event(username, op, file_id, "SUCCESS", details)
        return result

    # ----------------------------------------------------- authentication
    def login(self, username, password, client_id=None):
        users = config_manager.load_users()
        if username not in users:
            logger.log_event(username, "LOGIN_FAILED", None, "FAILED", "reason=unknown_user")
            raise DFSError("Login failed: user not found.")
        if users[username] != password:
            logger.log_event(username, "LOGIN_FAILED", None, "FAILED", "reason=wrong_password")
            raise DFSError("Login failed: incorrect password.")
        cid = client_id or f"client_{os.getpid()}"
        session_id = self.sessions.login(username, cid)
        logger.log_event(username, "LOGIN_SUCCESS", None, "SUCCESS", f"client={cid}")
        return session_id

    def logout(self, session_id):
        username = self.sessions.logout(session_id)
        if username is None:
            raise DFSError("Not logged in.")
        logger.log_event(username, "LOGOUT", None, "SUCCESS")

    # ------------------------------------------------------- file operations
    def create_file(self, session_id, file_name, permission):
        username, client_id = self._session(session_id)
        self._validate_name(file_name)
        level = self._normalize_permission(permission)
        file_id = self._file_id(username, file_name)

        def action():
            with self._file_lock(file_id, wait=0.0):
                if self.storage.get_metadata(file_id) is not None:
                    raise DFSError("File already exists.")
                replicas = self.storage.write_replicas(username, file_id, b"")
                now = time.time()
                self.storage.put_metadata(file_id, {
                    "file_id": file_id,
                    "name": file_name,
                    "owner": username,
                    "size": 0,
                    "checksum": sha256_bytes(b""),
                    "replicas": replicas,
                    "created": now,
                    "modified": now,
                })
                config_manager.set_permission(file_id, username, level)
            return file_id, f"permission={level} replicas={','.join(replicas)}"

        return self._run_queued(username, client_id, file_id, "CREATE_FILE", action)

    def read_file(self, session_id, file_name):
        username, client_id = self._session(session_id)
        file_id = self._resolve(username, file_name)
        meta = self.storage.get_metadata(file_id)
        if meta is None:
            raise DFSError(f"File not found: {file_name}")
        self._check(username, "read", file_id, meta.get("owner"), self._level(file_id))

        def action():
            with self._file_lock(file_id, shared=True, wait=READ_WAIT_SECONDS):
                current = self.storage.get_metadata(file_id)
                if current is None:
                    raise DFSError(f"File not found: {file_name}")
                data, repaired = self.storage.repair(file_id, current)
                if data is None:
                    raise DFSError("No valid replica is available for this file.")
            details = f"size={len(data)}"
            if repaired:
                details += " recovered=" + ",".join(repaired)
            return data.decode("utf-8", errors="replace"), details

        return self._run_queued(username, client_id, file_id, "READ_FILE", action)

    def write_file(self, session_id, file_name, content):
        username, client_id = self._session(session_id)
        file_id = self._resolve(username, file_name)
        meta = self.storage.get_metadata(file_id)
        if meta is None:
            raise DFSError(f"File not found: {file_name}")
        self._check(username, "write", file_id, meta.get("owner"), self._level(file_id))
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise DFSError("File exceeds the 500KB size limit.")

        def action():
            with self._file_lock(file_id, wait=0.0):
                current = self.storage.get_metadata(file_id)
                if current is None:
                    raise DFSError(f"File not found: {file_name}")
                replicas = self.storage.write_replicas(current["owner"], file_id, data)
                current.update({
                    "size": len(data),
                    "checksum": sha256_bytes(data),
                    "replicas": replicas,
                    "modified": time.time(),
                })
                self.storage.put_metadata(file_id, current)
            return None, f"size={len(data)} replicas={','.join(replicas)}"

        self._run_queued(username, client_id, file_id, "WRITE_FILE", action)
        return len(data)

    def delete_file(self, session_id, file_name):
        username, client_id = self._session(session_id)
        file_id = self._resolve(username, file_name)
        meta = self.storage.get_metadata(file_id)
        if meta is None:
            raise DFSError(f"File not found: {file_name}")
        self._check(username, "delete", file_id, meta.get("owner"), self._level(file_id))

        def action():
            with self._file_lock(file_id, wait=0.0):
                current = self.storage.get_metadata(file_id)
                if current is None:
                    raise DFSError(f"File not found: {file_name}")
                self.storage.remove_replicas(current["owner"], file_id)
                self.storage.delete_metadata(file_id)
                config_manager.remove_permission(file_id)
            return None, ""

        self._run_queued(username, client_id, file_id, "DELETE_FILE", action)

    def search(self, session_id, keyword):
        """Search every storage server for readable files whose name contains keyword."""
        username, _ = self._session(session_id)
        needle = keyword.lower()
        found = {}
        for server in self.storage.servers:
            for owner, file_id in self.storage.list_server_files(server):
                if file_id.startswith(owner + "_"):
                    name_part = file_id[len(owner) + 1:]
                else:
                    name_part = file_id
                if needle not in name_part.lower():
                    continue
                entry = found.setdefault(file_id, {"owner": owner, "name": name_part, "servers": []})
                entry["servers"].append(server)
        results = []
        for file_id in sorted(found):
            entry = found[file_id]
            if not self._allowed(username, "read", entry["owner"], self._level(file_id)):
                continue
            results.append({
                "file_id": file_id,
                "name": entry["name"],
                "owner": entry["owner"],
                "servers": sorted(entry["servers"]),
            })
        return results

    def list_files(self, session_id):
        """List the current user's files with their replica distribution."""
        username, _ = self._session(session_id)
        meta_all = self.storage.load_metadata()
        rows = []
        for file_id in sorted(meta_all):
            meta = meta_all[file_id]
            if meta.get("owner") != username:
                continue
            present = [s for s in self.storage.servers if self.storage.file_exists(s, username, file_id)]
            rows.append({
                "file_id": file_id,
                "name": meta.get("name", file_id),
                "size": meta.get("size", 0),
                "permission": self._level(file_id),
                "replicas": present,
            })
        return rows

    def integrity_check(self, session_id):
        username, _ = self._session(session_id)
        meta_all = self.storage.load_metadata()
        report = []
        for file_id in sorted(meta_all):
            statuses = self.storage.check_file(file_id, meta_all[file_id])
            consistent = all(state == "OK" for state in statuses.values())
            report.append({"file_id": file_id, "replicas": statuses, "consistent": consistent})
        logger.log_event(username, "INTEGRITY_CHECK", None, "SUCCESS", f"files={len(report)}")
        return report

    # ------------------------------------------------------------ system
    def system_status(self):
        servers = []
        for server in self.storage.servers:
            online = self.storage.is_available(server)
            servers.append({
                "name": server,
                "status": "ONLINE" if online else "OFFLINE",
                "files": len(self.storage.list_server_files(server)),
            })
        meta_all = self.storage.load_metadata()
        distribution = {}
        for file_id in sorted(meta_all):
            owner = meta_all[file_id].get("owner", "")
            distribution[file_id] = [
                s for s in self.storage.servers if self.storage.file_exists(s, owner, file_id)
            ]
        return {
            "active_sessions": len(self.sessions.active_sessions()),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "distribution": distribution,
        }

    def config_info(self):
        return {
            "storage_servers": len(self.storage.servers),
            "max_clients": self.sessions.max_clients,
            "cache_capacity": int(self.system_config.get("cache_size", 5)),
            "operation_timeout": int(self.lock_timeout),
            "replicas": int(self.system_config.get("replicas", len(self.storage.servers))),
        }

    def init_system(self):
        paths.ensure_base_dirs()
        config_manager.ensure_default_config()
        self.storage.ensure_server_dirs()
        logger.log_event(None, "INIT", None, "SUCCESS")

    def cleanup_system(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                full = os.path.join(directory, entry)
                try:
                    if os.path.isdir(full) and not os.path.islink(full):
                        shutil.rmtree(full)
                    else:
                        os.remove(full)
                except OSError:
                    pass
        paths.ensure_base_dirs()
        self.storage.ensure_server_dirs()
        config_manager.reset_permissions()
        logger.log_event(None, "CLEANUP", None, "SUCCESS")
