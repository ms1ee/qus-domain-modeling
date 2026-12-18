"""Proxy: the coordinator between clients, metadata and storage servers.

Handles sessions, permission checks, concurrency control, operation queue
records, operation logging, replication and recovery.
"""

import os
import shutil
import time
import uuid
from contextlib import contextmanager

from distributed_fs import op_queue
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation, log_permission_check
from distributed_fs.metadata import file_id_for, load_index, save_index, validate_file_name
from distributed_fs.paths import (
    CLIENTS_DIR,
    LOGS_DIR,
    SERVERS_DIR,
    client_cache_dir,
    client_cache_dirs,
    ensure_layout,
    server_root,
)
from distributed_fs.permissions import (
    OP_DELETE,
    OP_READ,
    OP_WRITE,
    get_level,
    is_allowed,
    load_permissions,
    normalize_level,
    save_permissions,
)
from distributed_fs.session import load_sessions, prune_sessions, save_sessions
from distributed_fs.settings import ensure_config_files, load_system_config, load_users
from distributed_fs.storage import StorageCluster, checksum_of

STATE_LOCK = "state"
STATE_WAIT = 5.0
FILE_WAIT = 0.2
BUSY_FILE = "File is being written by another process. Please retry later."
BUSY_SYSTEM = "System is busy. Please retry later."


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _remove_path(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, ignore_errors=True)
    else:
        try:
            os.remove(path)
        except OSError:
            pass


def _distribution_label(count, total):
    if count >= total:
        return "replicated"
    if count > 0:
        return "degraded"
    return "lost"


class Proxy:
    def __init__(self):
        ensure_layout()
        ensure_config_files()
        self.system_config = load_system_config()
        self.storage = StorageCluster()
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.max_file_size = int(self.system_config.get("max_file_size", 512 * 1024))
        self.operation_timeout = float(self.system_config.get("operation_timeout", 30))

    # ------------------------------------------------------------------ locks
    def _try_lock(self, name, wait):
        lock = FileLock(name, stale_after=self.operation_timeout)
        return lock if lock.acquire(wait) else None

    @contextmanager
    def _locked(self, name, wait, busy_message):
        lock = self._try_lock(name, wait)
        if lock is None:
            raise FSError(busy_message)
        try:
            yield
        finally:
            lock.release()

    def _state_lock(self):
        return self._locked(STATE_LOCK, STATE_WAIT, BUSY_SYSTEM)

    def _file_lock(self, file_id):
        return self._locked(f"file_{file_id}", FILE_WAIT, BUSY_FILE)

    # --------------------------------------------------------------- sessions
    def _session(self, session_id):
        sessions = load_sessions()
        session = sessions.get(session_id) if session_id else None
        if not isinstance(session, dict) or session.get("status") != "online":
            raise FSError("Not logged in. Please login first.")
        return session

    def login(self, username, password, client_id=None):
        client_id = str(client_id) if client_id is not None else str(os.getpid())
        users = load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "invalid credentials", client_id)
            raise FSError("Login failed: invalid username or password.")

        with self._state_lock():
            sessions = prune_sessions(load_sessions())
            if len(sessions) >= self.max_clients:
                save_sessions(sessions)
                log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "maximum clients reached", client_id)
                raise FSError("Maximum number of clients reached.")
            session_id = uuid.uuid4().hex
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "pid": os.getpid(),
                "username": username,
                "status": "online",
                "login_time": _now(),
            }
            save_sessions(sessions)

        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}", client_id)
        return session_id

    def logout(self, session_id):
        with self._state_lock():
            sessions = prune_sessions(load_sessions())
            session = sessions.pop(session_id, None)
            save_sessions(sessions)
        if session is not None:
            log_operation(session["username"], "LOGOUT", "-", "SUCCESS", "", session.get("client_id"))
        return session is not None

    # ---------------------------------------------------------- authorisation
    def _resolve(self, session, name):
        """Current user's file of that name, else another user's file of that name."""
        validate_file_name(name)
        index = load_index()
        own = file_id_for(session["username"], name)
        if own in index:
            return own
        for file_id in sorted(index):
            if index[file_id].get("name") == name:
                return file_id
        raise FSError(f"File not found: {name}")

    def _authorize(self, session, operation, file_id, owner, level):
        user = session["username"]
        granted = is_allowed(level, operation, user, owner)
        log_permission_check(user, operation, file_id, level, granted, session.get("client_id"))
        if not granted:
            raise FSError("Permission denied.")

    def check_access(self, session_id, file_name, operation=OP_READ):
        """Verify that the session may perform operation on file_name."""
        session = self._session(session_id)
        file_id = self._resolve(session, file_name)
        index = load_index()
        entry = index.get(file_id)
        if entry is None:
            raise FSError(f"File not found: {file_name}")
        level = get_level(load_permissions(), file_id)
        self._authorize(session, operation, file_id, entry["owner"], level)
        return file_id

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, name, permission="private"):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(name)
        level = normalize_level(permission)
        file_id = file_id_for(user, name)

        with self._file_lock(file_id), self._state_lock():
            index = load_index()
            if file_id in index:
                raise FSError("File already exists.")
            record = op_queue.begin(session.get("client_id"), user, "CREATE_FILE", file_id)
            try:
                replicas = self.storage.write_replicas(user, file_id, "")
                now = _now()
                index[file_id] = {
                    "file_id": file_id,
                    "name": name,
                    "owner": user,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": checksum_of(""),
                    "replicas": replicas,
                }
                save_index(index)
                permissions = load_permissions()
                permissions[file_id] = level
                save_permissions(permissions)
            except Exception:
                op_queue.complete(record, "FAILED")
                raise
            op_queue.complete(record, "COMPLETED")

        self.invalidate_caches(name)
        log_permission_check(user, "create", file_id, level, True, session.get("client_id"))
        log_operation(user, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}", session.get("client_id"))
        return file_id

    def write_file(self, session_id, name, content):
        session = self._session(session_id)
        user = session["username"]
        if not isinstance(content, str):
            content = str(content)
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            raise FSError("File exceeds the maximum size of 500KB.")
        file_id = self._resolve(session, name)

        with self._file_lock(file_id), self._state_lock():
            index = load_index()
            entry = index.get(file_id)
            if entry is None:
                raise FSError(f"File not found: {name}")
            level = get_level(load_permissions(), file_id)
            self._authorize(session, OP_WRITE, file_id, entry["owner"], level)
            record = op_queue.begin(session.get("client_id"), user, "WRITE_FILE", file_id)
            try:
                replicas = self.storage.write_replicas(entry["owner"], file_id, content)
                entry.update(
                    size=size,
                    checksum=checksum_of(content),
                    modified=_now(),
                    replicas=replicas,
                )
                save_index(index)
            except Exception:
                op_queue.complete(record, "FAILED")
                raise
            op_queue.complete(record, "COMPLETED")

        self.invalidate_caches(name)
        log_operation(user, "WRITE_FILE", file_id, "SUCCESS", f"size={size}", session.get("client_id"))

    def read_file(self, session_id, name):
        session = self._session(session_id)
        file_id = self._resolve(session, name)
        index = load_index()
        entry = index.get(file_id)
        if entry is None:
            raise FSError(f"File not found: {name}")
        level = get_level(load_permissions(), file_id)
        self._authorize(session, OP_READ, file_id, entry["owner"], level)

        content, missing = self.storage.read_replicas(entry["owner"], file_id, entry.get("checksum"))
        if missing:
            self._repair(file_id, entry["owner"], content, missing)
        log_operation(session["username"], "READ_FILE", file_id, "SUCCESS",
                      f"size={len(content.encode('utf-8'))}", session.get("client_id"))
        return content

    def _repair(self, file_id, owner, content, missing):
        """Recover missing replicas from a good copy, if no writer is active."""
        lock = self._try_lock(f"file_{file_id}", 0.0)
        if lock is None:
            return
        try:
            with self._state_lock():
                index = load_index()
                entry = index.get(file_id)
                if entry is None:
                    return
                repaired = self.storage.repair_replicas(owner, file_id, content, missing)
                if repaired:
                    entry["replicas"] = self.storage.locations(owner, file_id)
                    save_index(index)
                    log_operation("system", "RECOVERY", file_id, "SUCCESS", f"restored={','.join(repaired)}")
        except FSError:
            pass
        finally:
            lock.release()

    def delete_file(self, session_id, name):
        session = self._session(session_id)
        user = session["username"]
        file_id = self._resolve(session, name)

        with self._file_lock(file_id), self._state_lock():
            index = load_index()
            entry = index.get(file_id)
            if entry is None:
                raise FSError(f"File not found: {name}")
            level = get_level(load_permissions(), file_id)
            self._authorize(session, OP_DELETE, file_id, entry["owner"], level)
            record = op_queue.begin(session.get("client_id"), user, "DELETE_FILE", file_id)
            try:
                self.storage.delete_replicas(entry["owner"], file_id)
                index.pop(file_id, None)
                save_index(index)
                permissions = load_permissions()
                permissions.pop(file_id, None)
                save_permissions(permissions)
            except Exception:
                op_queue.complete(record, "FAILED")
                raise
            op_queue.complete(record, "COMPLETED")

        self.invalidate_caches(name)
        log_operation(user, "DELETE_FILE", file_id, "SUCCESS", "", session.get("client_id"))

    def list_files(self, session_id, target_user=None):
        session = self._session(session_id)
        me = session["username"]
        target = target_user or me
        if target not in load_users():
            raise FSError(f"Unknown user: {target}")
        index = load_index()
        permissions = load_permissions()
        total = len(self.storage.servers)
        result = []
        for file_id in sorted(index):
            entry = index[file_id]
            if entry.get("owner") != target:
                continue
            level = get_level(permissions, file_id)
            if not is_allowed(level, OP_READ, me, target):
                continue
            locations = self.storage.locations(target, file_id)
            result.append({
                "file_id": file_id,
                "name": entry.get("name"),
                "owner": target,
                "permission": level,
                "size": entry.get("size", 0),
                "locations": locations,
                "distribution": _distribution_label(len(locations), total),
            })
        log_operation(me, "LIST_FILES", target, "SUCCESS", f"count={len(result)}", session.get("client_id"))
        return result

    def search(self, session_id, keyword):
        session = self._session(session_id)
        me = session["username"]
        needle = str(keyword).strip().lower()
        if not needle:
            raise FSError("Usage: search <keyword>")
        index = load_index()
        permissions = load_permissions()
        found = {}

        for file_id in sorted(index):
            entry = index[file_id]
            name = entry.get("name", "")
            if needle not in name.lower():
                continue
            owner = entry.get("owner")
            found[file_id] = {
                "file_id": file_id,
                "name": name,
                "owner": owner,
                "locations": self.storage.locations(owner, file_id),
                "cached": False,
                "readable": is_allowed(get_level(permissions, file_id), OP_READ, me, owner),
            }

        for server in self.storage.servers:
            if not self.storage.is_available(server):
                continue
            root = server_root(server)
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_name in sorted(os.listdir(owner_dir)):
                    if file_name.startswith(".") or not os.path.isfile(os.path.join(owner_dir, file_name)):
                        continue
                    prefix = owner + "_"
                    name = file_name[len(prefix):] if file_name.startswith(prefix) else file_name
                    if needle not in name.lower():
                        continue
                    if file_name in found:
                        if server not in found[file_name]["locations"]:
                            found[file_name]["locations"].append(server)
                    else:
                        found[file_name] = {
                            "file_id": file_name,
                            "name": name,
                            "owner": owner,
                            "locations": [server],
                            "cached": False,
                            "readable": is_allowed(get_level(permissions, file_name), OP_READ, me, owner),
                        }

        cache_dir = client_cache_dir(session.get("client_id"))
        cached_names = set()
        if os.path.isdir(cache_dir):
            for name in os.listdir(cache_dir):
                if needle in name.lower() and os.path.isfile(os.path.join(cache_dir, name)):
                    cached_names.add(name)
        for entry in found.values():
            if entry["name"] in cached_names:
                entry["cached"] = True
        for name in sorted(cached_names):
            if not any(e["name"] == name for e in found.values()):
                found[f"cache:{name}"] = {
                    "file_id": None,
                    "name": name,
                    "owner": None,
                    "locations": [],
                    "cached": True,
                    "readable": True,
                }

        results = [found[key] for key in sorted(found)]
        log_operation(me, "SEARCH", needle, "SUCCESS", f"matches={len(results)}", session.get("client_id"))
        return results

    # -------------------------------------------------------------- cache
    def invalidate_caches(self, file_name):
        """Remove a stale cached copy from every client cache."""
        for directory in client_cache_dirs():
            path = os.path.join(directory, file_name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    # ----------------------------------------------------------- admin
    def integrity(self):
        """Check every file's replicas, recovering bad copies where possible."""
        results = []
        with self._state_lock():
            index = load_index()
            changed = False
            for file_id in sorted(index):
                entry = index[file_id]
                info = self.storage.check_integrity(entry["owner"], file_id, entry.get("checksum"))
                if info["locations"] != entry.get("replicas"):
                    entry["replicas"] = info["locations"]
                    changed = True
                results.append({
                    "file_id": file_id,
                    "name": entry.get("name"),
                    "owner": entry.get("owner"),
                    "status": info["status"],
                    "replicas": info["replicas"],
                })
            if changed:
                save_index(index)
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    def status(self):
        sessions = prune_sessions(load_sessions())
        active = [
            {"client_id": s.get("client_id"), "username": s.get("username"), "pid": s.get("pid")}
            for s in sessions.values()
        ]
        index = load_index()
        files = [
            {"file_id": fid, "name": e.get("name"), "owner": e.get("owner"),
             "locations": self.storage.locations(e.get("owner"), fid)}
            for fid, e in sorted(index.items())
        ]
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "servers": self.storage.health(),
            "files": files,
        }

    def config(self):
        return dict(self.system_config)

    def init(self):
        ensure_layout()
        ensure_config_files()
        log_operation("system", "INIT", "-", "SUCCESS", "")

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                _remove_path(os.path.join(directory, entry))
        ensure_layout()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
