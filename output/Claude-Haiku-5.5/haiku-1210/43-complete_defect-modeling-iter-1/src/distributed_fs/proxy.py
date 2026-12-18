"""Proxy server: authenticates users, enforces permissions, coordinates storage."""

import datetime
import os
import shutil
import uuid
from contextlib import contextmanager

from distributed_fs import config_store, opqueue, oplog, paths
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.storage import ReplicaStore, sha256_text

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
BUSY_MESSAGE = "File is being written by another process, please retry later."
REGISTRY_RESOURCE = "registry"
SESSION_RESOURCE = "sessions"


def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class Proxy:
    def __init__(self):
        paths.ensure_base_dirs()
        config_store.ensure_default_config()
        self.system_config = config_store.load_system_config()
        self.storage = ReplicaStore(self.system_config["storage_servers"])
        self.storage.ensure_server_dirs()
        self.max_clients = int(self.system_config["max_clients"])
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ------------------------------------------------------------------
    # Session helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _live(sessions):
        return {sid: s for sid, s in sessions.items()
                if isinstance(s, dict)
                and s.get("login_status") == "online"
                and _pid_alive(s.get("pid"))}

    def _get_session(self, session_id):
        session = config_store.load_sessions().get(session_id) if session_id else None
        if not isinstance(session, dict) or session.get("login_status") != "online":
            raise FSError("Please login first.")
        return session

    @contextmanager
    def _operation(self, session, operation_type, target, details=""):
        """Record the operation in the queue and the operation log."""
        user = session.get("username")
        entry = opqueue.enqueue(session.get("client_id", "unknown"), operation_type, target)
        try:
            yield
        except Exception as exc:
            opqueue.complete(entry, "failed")
            oplog.log_operation(user, operation_type, target, "FAILED", str(exc))
            raise
        opqueue.complete(entry, "completed")
        oplog.log_operation(user, operation_type, target, "SUCCESS", details)

    # ------------------------------------------------------------------
    # File helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_name(file_name):
        if (not file_name or file_name in (".", "..") or "/" in file_name
                or "\\" in file_name or ".tmp-" in file_name):
            raise FSError("Invalid file name.")

    def _find_file(self, username, name):
        """Resolve a name to the user's own file, else another user's file."""
        registry = config_store.load_permissions()
        own_id = f"{username}_{name}"
        meta = registry.get(own_id)
        if (isinstance(meta, dict) and meta.get("owner") == username
                and self.storage.file_exists(username, own_id)):
            return own_id, meta
        for file_id in sorted(registry):
            meta = registry[file_id]
            if (isinstance(meta, dict) and meta.get("name") == name
                    and meta.get("owner") != username
                    and self.storage.file_exists(meta.get("owner"), file_id)):
                return file_id, meta
        raise FSError("File not found.")

    @staticmethod
    def _check_permission(username, file_id, meta, operation):
        level = meta.get("level", "private")
        owner = meta.get("owner")
        if owner == username:
            allowed = True
        elif operation == "read":
            allowed = level in ("full", "writable", "readonly")
        elif operation == "write":
            allowed = level in ("full", "writable")
        elif operation == "delete":
            allowed = level == "full"
        else:
            allowed = False
        result = "GRANTED" if allowed else "DENIED"
        oplog.log_operation(username, "PERMISSION_CHECK", file_id, result,
                            f"operation={operation} permission={level}")
        if not allowed:
            raise FSError("Permission denied.")

    @staticmethod
    def _log_repairs(file_id, repaired):
        for server_id in repaired:
            oplog.log_operation("system", "RECOVER_REPLICA", file_id,
                                "RECOVERED", f"server={server_id}")

    # ------------------------------------------------------------------
    # User session operations
    # ------------------------------------------------------------------
    def login(self, username, password, client_id):
        password_on_file = config_store.find_user_password(username)
        if password_on_file is None:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED", "unknown user")
            raise FSError("User not found.")
        if password_on_file != password:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED", "incorrect password")
            raise FSError("Incorrect password.")
        with FileLock(SESSION_RESOURCE, self.timeout, self.timeout):
            sessions = self._live(config_store.load_sessions())
            if len(sessions) >= self.max_clients:
                oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED",
                                    "maximum clients reached")
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": _now_iso(),
                "pid": os.getpid(),
            }
            config_store.save_sessions(sessions)
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        with FileLock(SESSION_RESOURCE, self.timeout, self.timeout):
            sessions = config_store.load_sessions()
            session = sessions.pop(session_id, None)
            config_store.save_sessions(self._live(sessions))
        if isinstance(session, dict):
            oplog.log_operation(session.get("username"), "LOGOUT", "-", "SUCCESS",
                                f"client={session.get('client_id')}")
        return "Logged out."

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._get_session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission level. Use full, writable, readonly or private.")
        file_id = f"{user}_{file_name}"
        with self._operation(session, "CREATE_FILE", file_id, f"permission={permission}"):
            with FileLock(f"file:{file_id}", self.timeout, 0, BUSY_MESSAGE):
                if self.storage.file_exists(user, file_id):
                    raise FSError("File already exists.")
                with FileLock(REGISTRY_RESOURCE, self.timeout, self.timeout):
                    self.storage.write_replicas(user, file_id, "")
                    registry = config_store.load_permissions()
                    registry[file_id] = {
                        "owner": user,
                        "name": file_name,
                        "level": permission,
                        "created": _now_iso(),
                        "size": 0,
                        "checksum": sha256_text(""),
                    }
                    config_store.save_permissions(registry)
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._get_session(session_id)
        user = session["username"]
        with self._operation(session, "READ_FILE", file_name):
            file_id, meta = self._find_file(user, file_name)
            self._check_permission(user, file_id, meta, "read")
            content, repaired = self.storage.read_content(
                meta["owner"], file_id, meta.get("checksum"))
            self._log_repairs(file_id, repaired)
        return content

    def verify_cached_read(self, session_id, file_name):
        """Permission check for a read served from the client cache (logs CACHE_HIT)."""
        session = self._get_session(session_id)
        user = session["username"]
        file_id, meta = self._find_file(user, file_name)
        self._check_permission(user, file_id, meta, "read")
        oplog.log_operation(user, "CACHE_HIT", file_id, "HIT", "served from local cache")
        return file_id

    def write_file(self, session_id, file_name, content):
        session = self._get_session(session_id)
        user = session["username"]
        if not isinstance(content, str):
            content = str(content)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError(f"File exceeds the size limit of {self.max_file_size} bytes.")
        with self._operation(session, "WRITE_FILE", file_name, f"size={size}"):
            file_id, meta = self._find_file(user, file_name)
            self._check_permission(user, file_id, meta, "write")
            with FileLock(f"file:{file_id}", self.timeout, 0, BUSY_MESSAGE):
                written = self.storage.write_replicas(meta["owner"], file_id, content)
                with FileLock(REGISTRY_RESOURCE, self.timeout, self.timeout):
                    registry = config_store.load_permissions()
                    entry = registry.get(file_id)
                    if isinstance(entry, dict):
                        entry.update({"size": size, "checksum": sha256_text(content),
                                      "modified": _now_iso()})
                        config_store.save_permissions(registry)
                if len(written) < len(self.storage.server_ids):
                    oplog.log_operation(user, "REPLICA_DEGRADED", file_id, "WARNING",
                                        f"written to {','.join(written)}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._get_session(session_id)
        user = session["username"]
        with self._operation(session, "DELETE_FILE", file_name):
            file_id, meta = self._find_file(user, file_name)
            self._check_permission(user, file_id, meta, "delete")
            with FileLock(f"file:{file_id}", self.timeout, 0, BUSY_MESSAGE):
                self.storage.delete_replicas(meta["owner"], file_id)
                with FileLock(REGISTRY_RESOURCE, self.timeout, self.timeout):
                    registry = config_store.load_permissions()
                    registry.pop(file_id, None)
                    config_store.save_permissions(registry)
        return "File deleted successfully."

    def search(self, session_id, keyword):
        session = self._get_session(session_id)
        user = session["username"]
        keyword = keyword or ""
        with self._operation(session, "SEARCH_FILES", keyword or "*"):
            registry = config_store.load_permissions()
            results = []
            for item in self.storage.scan(keyword):
                meta = registry.get(item["file_id"], {})
                if item["owner"] != user and meta.get("level") == "private":
                    continue
                item["permission"] = meta.get("level", "unknown")
                results.append(item)
        return results

    def list_files(self, session_id, target_user=None):
        session = self._get_session(session_id)
        user = session["username"]
        owner = target_user or user
        with self._operation(session, "LIST_FILES", owner):
            registry = config_store.load_permissions()
            entries = []
            for file_id in sorted(registry):
                meta = registry[file_id]
                if not isinstance(meta, dict) or meta.get("owner") != owner:
                    continue
                if owner != user and meta.get("level") == "private":
                    continue
                states, _ = self.storage.check_replicas(owner, file_id, meta.get("checksum"))
                if all(state == "missing" for state in states.values()):
                    continue
                entries.append({
                    "file_id": file_id,
                    "name": meta.get("name"),
                    "owner": owner,
                    "permission": meta.get("level"),
                    "size": meta.get("size", 0),
                    "replicas": states,
                })
        return entries

    # ------------------------------------------------------------------
    # System operations
    # ------------------------------------------------------------------
    def integrity(self):
        """Check every file's replicas and repair what can be repaired."""
        registry = config_store.load_permissions()
        report = []
        for file_id in sorted(registry):
            meta = registry[file_id]
            if not isinstance(meta, dict):
                continue
            owner = meta.get("owner")
            states, content = self.storage.check_replicas(owner, file_id, meta.get("checksum"))
            if content is None:
                if all(state == "missing" for state in states.values()):
                    continue  # stale registry entry without any stored copy
                status = "LOST"
                repaired = []
                final = dict(states)
            else:
                repaired = self.storage.repair(owner, file_id, content, states)
                final = {sid: ("ok" if sid in repaired else state)
                         for sid, state in states.items()}
                if all(state == "ok" for state in final.values()):
                    status = "RECOVERED" if repaired else "CONSISTENT"
                else:
                    status = "DEGRADED"
            self._log_repairs(file_id, repaired)
            oplog.log_operation("system", "INTEGRITY_CHECK", file_id, status,
                                ", ".join(f"{sid}={state}" for sid, state in sorted(final.items())))
            report.append({
                "file_id": file_id,
                "owner": owner,
                "name": meta.get("name"),
                "status": status,
                "replicas": final,
            })
        return report

    def status(self):
        sessions = self._live(config_store.load_sessions())
        clients = [{
            "client_id": s.get("client_id"),
            "username": s.get("username"),
            "login_time": s.get("login_time"),
            "pid": s.get("pid"),
        } for _, s in sorted(sessions.items(), key=lambda kv: str(kv[1].get("login_time")))]
        return {
            "active_clients": clients,
            "max_clients": self.max_clients,
            "servers": self.storage.health_report(),
            "distribution": self.storage.distribution(),
        }

    def config_view(self):
        return {
            "storage_servers": len(self.system_config["storage_servers"]),
            "max_clients": self.max_clients,
            "cache_capacity": int(self.system_config["cache_size"]),
            "operation_timeout": self.timeout,
            "max_file_size": self.max_file_size,
        }

    def init_system(self):
        paths.ensure_base_dirs(self.system_config["storage_servers"])
        config_store.ensure_default_config()
        self.storage.ensure_server_dirs()
        return "System initialized."

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                full_path = os.path.join(directory, entry)
                if os.path.isdir(full_path) and not os.path.islink(full_path):
                    shutil.rmtree(full_path, ignore_errors=True)
                else:
                    try:
                        os.remove(full_path)
                    except OSError:
                        pass
        paths.ensure_base_dirs(self.system_config["storage_servers"])
        self.storage.ensure_server_dirs()
        return "System cleaned up."
