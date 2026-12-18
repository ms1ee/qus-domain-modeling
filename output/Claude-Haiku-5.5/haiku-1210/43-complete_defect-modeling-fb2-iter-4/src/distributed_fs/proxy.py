"""Proxy server: authentication, sessions, permission checks and storage coordination."""
import copy
import os
import shutil
import time
import uuid

from distributed_fs.concurrency import acquire_lock, queued_operation, wait_for_writers
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.permissions import is_allowed
from distributed_fs.settings import (
    CLIENTS_DIR,
    DEFAULT_OPERATION_TIMEOUT,
    DEFAULT_PERMISSION,
    DEFAULT_SYSTEM_CONFIG,
    DEFAULT_USERS,
    LOGS_DIR,
    MAX_FILE_SIZE,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVER_NAMES,
    SERVERS_DIR,
    SESSIONS_FILE,
    SYSTEM_CONFIG_FILE,
    USERS_FILE,
    ensure_config_files,
    ensure_directories,
    load_json,
    save_json,
)
from distributed_fs.storage import (
    content_hash,
    content_size,
    find_file,
    inspect_replicas,
    load_metadata,
    recover_replicas,
    remove_replicas,
    replica_exists,
    save_metadata,
    server_status,
    store_replicas,
    validate_file_name,
)


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        self.initialize()
        config = copy.deepcopy(DEFAULT_SYSTEM_CONFIG)
        loaded = load_json(SYSTEM_CONFIG_FILE, {})
        if isinstance(loaded, dict):
            config.update(loaded)
        config["storage_server_count"] = len(SERVER_NAMES)
        self.system_config = config

    # ------------------------------------------------------------------ setup
    def initialize(self):
        ensure_directories()
        ensure_config_files()
        return "System initialized."

    def _timeout(self):
        try:
            return int(self.system_config.get("operation_timeout", DEFAULT_OPERATION_TIMEOUT))
        except (TypeError, ValueError):
            return DEFAULT_OPERATION_TIMEOUT

    def _max_clients(self):
        try:
            return int(self.system_config.get("max_clients", 3))
        except (TypeError, ValueError):
            return 3

    # --------------------------------------------------------------- helpers
    def _sessions(self):
        data = load_json(SESSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_sessions(self, sessions):
        save_json(SESSIONS_FILE, sessions)

    def _session_guard(self):
        return acquire_lock("sessions", "proxy", self._timeout(), wait=5.0,
                            busy_message="Session store is busy, please retry later.")

    def _session(self, session_id):
        info = self._sessions().get(session_id) if session_id else None
        if not info or info.get("loginStatus") != "online":
            raise FSError("Not logged in. Please login first.")
        return info

    def _load_permissions(self):
        data = load_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_permissions(self, perms):
        save_json(PERMISSIONS_FILE, perms)

    def _permission_level(self, file_id):
        return self._load_permissions().get(file_id, DEFAULT_PERMISSION)

    def _authorize(self, username, file_id, owner, operation):
        level = self._permission_level(file_id)
        allowed = is_allowed(username, owner, level, operation)
        log_permission_check(username, operation.upper(), file_id, level, allowed)
        if not allowed:
            raise FSError("Permission denied.")
        return level

    def _find(self, username, file_name):
        file_id = find_file(load_metadata(), username, file_name)
        if file_id is None:
            raise FSError("File not found.")
        return file_id

    def _try_recover(self, file_id, owner, states, good):
        """Recover damaged replicas under the file lock; skip silently if a writer is active."""
        if good is None or all(state == "ok" for state in states.values()):
            return []
        try:
            with acquire_lock(file_id, "recovery", self._timeout(), wait=0.0):
                return recover_replicas(owner, file_id, states, good)
        except FSError:
            return []

    # ---------------------------------------------------------- authentication
    def login(self, username, password):
        users = load_json(USERS_FILE, DEFAULT_USERS)
        record = users.get(username) if isinstance(users, dict) else None
        if not isinstance(record, dict):
            log_operation(username, "LOGIN_FAILED", "-", "USER_NOT_FOUND")
            raise FSError("User does not exist.")
        if record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "WRONG_PASSWORD")
            raise FSError("Incorrect password.")

        with self._session_guard():
            sessions = {sid: s for sid, s in self._sessions().items()
                        if s.get("loginStatus") == "online"}
            if len(sessions) >= self._max_clients():
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "sessionId": session_id,
                "clientId": f"client_{os.getpid()}",
                "username": username,
                "loginStatus": "online",
                "loginTime": _now(),
            }
            self._save_sessions(sessions)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        info = self._session(session_id)
        with self._session_guard():
            sessions = self._sessions()
            if session_id in sessions:
                sessions[session_id]["loginStatus"] = "offline"
            self._save_sessions(sessions)
        log_operation(info["username"], "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------ file ops
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: " + ", ".join(PERMISSION_LEVELS) + ".")
        file_id = f"{username}_{file_name}"
        with queued_operation(session["clientId"], "CREATE_FILE", username, file_id):
            with acquire_lock(file_id, username, self._timeout(), wait=0.0):
                meta = load_metadata()
                if file_id in meta:
                    raise FSError("File already exists.")
                replicas = store_replicas(username, file_id, "")
                meta[file_id] = {
                    "owner": username,
                    "name": file_name,
                    "created": _now(),
                    "size": 0,
                    "sha256": content_hash(""),
                    "replicas": replicas,
                }
                save_metadata(meta)
                perms = self._load_permissions()
                perms[file_id] = permission
                self._save_permissions(perms)
        log_operation(username, "CREATE_FILE", file_id, "SUCCESS", permission, "-")

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        file_id = self._find(username, file_name)
        wait_for_writers(file_id, self._timeout())
        meta = load_metadata()
        info = meta[file_id]
        owner = info["owner"]
        level = self._authorize(username, file_id, owner, "read")

        states, good = inspect_replicas(owner, file_id, info.get("sha256"))
        if good is None:
            raise FSError("File data unavailable on all storage servers.")
        self._try_recover(file_id, owner, states, good)
        new_replicas = [s for s in SERVER_NAMES if states[s] in ("ok", "recovered")]
        if new_replicas != info.get("replicas"):
            meta = load_metadata()
            if file_id in meta:
                meta[file_id]["replicas"] = new_replicas
                save_metadata(meta)
        log_operation(username, "READ_FILE", file_id, "SUCCESS", level, "PASS")
        return good

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        if content_size(content) > MAX_FILE_SIZE:
            raise FSError("File exceeds the 500KB size limit.")
        file_id = self._find(username, file_name)
        owner = load_metadata()[file_id]["owner"]
        level = self._authorize(username, file_id, owner, "write")
        with queued_operation(session["clientId"], "WRITE_FILE", username, file_id):
            with acquire_lock(file_id, username, self._timeout(), wait=0.0):
                replicas = store_replicas(owner, file_id, content)
                meta = load_metadata()
                if file_id in meta:
                    meta[file_id]["size"] = content_size(content)
                    meta[file_id]["sha256"] = content_hash(content)
                    meta[file_id]["replicas"] = replicas
                    save_metadata(meta)
        log_operation(username, "WRITE_FILE", file_id, "SUCCESS", level, "PASS")

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        file_id = self._find(username, file_name)
        owner = load_metadata()[file_id]["owner"]
        level = self._authorize(username, file_id, owner, "delete")
        with queued_operation(session["clientId"], "DELETE_FILE", username, file_id):
            with acquire_lock(file_id, username, self._timeout(), wait=0.0):
                remove_replicas(owner, file_id)
                meta = load_metadata()
                meta.pop(file_id, None)
                save_metadata(meta)
                perms = self._load_permissions()
                perms.pop(file_id, None)
                self._save_permissions(perms)
        log_operation(username, "DELETE_FILE", file_id, "SUCCESS", level, "PASS")

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        username = session["username"]
        needle = (keyword or "").lower()
        perms = self._load_permissions()
        found = {}
        for server in SERVER_NAMES:
            base = os.path.join(SERVERS_DIR, server)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                prefix = owner + "_"
                for entry in sorted(os.listdir(owner_dir)):
                    if entry.startswith(".") or not entry.startswith(prefix):
                        continue
                    name = entry[len(prefix):]
                    if needle not in name.lower():
                        continue
                    level = perms.get(entry, DEFAULT_PERMISSION)
                    if not is_allowed(username, owner, level, "read"):
                        continue
                    item = found.setdefault(entry, {
                        "file_id": entry,
                        "name": name,
                        "owner": owner,
                        "permission": level,
                        "locations": [],
                    })
                    item["locations"].append(server)
        return [found[key] for key in sorted(found)]

    def list_files(self, session_id):
        session = self._session(session_id)
        username = session["username"]
        meta = load_metadata()
        perms = self._load_permissions()
        result = []
        for file_id in sorted(meta):
            info = meta[file_id]
            if info.get("owner") != username:
                continue
            owner = info["owner"]
            result.append({
                "file_id": file_id,
                "name": info.get("name"),
                "owner": owner,
                "permission": perms.get(file_id, DEFAULT_PERMISSION),
                "size": info.get("size", 0),
                "replicas": [s for s in SERVER_NAMES if replica_exists(s, owner, file_id)],
            })
        return result

    # ------------------------------------------------------ system functions
    def integrity_check(self):
        meta = load_metadata()
        results = []
        changed = False
        for file_id in sorted(meta):
            info = meta[file_id]
            owner = info["owner"]
            states, good = inspect_replicas(owner, file_id, info.get("sha256"))
            recovered = self._try_recover(file_id, owner, states, good)
            if good is None:
                status = "LOST"
            elif all(state in ("ok", "recovered") for state in states.values()):
                status = "RECOVERED" if recovered else "CONSISTENT"
            else:
                status = "DEGRADED"
            new_replicas = [s for s in SERVER_NAMES if states[s] in ("ok", "recovered")]
            if new_replicas != info.get("replicas"):
                info["replicas"] = new_replicas
                changed = True
            results.append({"file_id": file_id, "owner": owner,
                            "replicas": dict(states), "status": status})
        if changed:
            save_metadata(meta)
        return results

    def status(self):
        sessions = self._sessions()
        active = [{
            "session_id": sid,
            "client_id": s.get("clientId"),
            "username": s.get("username"),
            "login_time": s.get("loginTime"),
        } for sid, s in sorted(sessions.items()) if s.get("loginStatus") == "online"]
        meta = load_metadata()
        distribution = {}
        for file_id in sorted(meta):
            owner = meta[file_id]["owner"]
            distribution[file_id] = [s for s in SERVER_NAMES if replica_exists(s, owner, file_id)]
        return {
            "active_clients": active,
            "max_clients": self._max_clients(),
            "storage_servers": {s: server_status(s) for s in SERVER_NAMES},
            "file_distribution": distribution,
        }

    def config(self):
        return {
            "storage_server_count": len(SERVER_NAMES),
            "max_clients": self._max_clients(),
            "cache_size": self.system_config.get("cache_size"),
            "operation_timeout": self._timeout(),
        }

    def cleanup(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        save_json(PERMISSIONS_FILE, {})
        save_json(SESSIONS_FILE, {})
        self.initialize()
        return "System data cleaned up."
