"""Proxy layer: the entry point used by clients to reach the storage servers.

It owns session management, permission enforcement, replication and recovery,
the operation queue and the operation log.
"""
import os
import time
import uuid

from distributed_fs import opqueue
from distributed_fs.errors import DFSError
from distributed_fs.locks import FILE_BUSY_MESSAGE, ResourceLock, is_locked
from distributed_fs.oplog import log_operation
from distributed_fs.paths import (
    CLIENTS_DIR,
    INDEX_FILE,
    LOGS_DIR,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SESSIONS_FILE,
)
from distributed_fs.permissions import is_allowed
from distributed_fs.settings import (
    PERMISSION_LEVELS,
    clear_directory,
    ensure_layout,
    load_system,
    load_users,
)
from distributed_fs.storage import (
    CORRUPT,
    MISSING,
    OK,
    REPAIRED,
    UNAVAILABLE,
    StorageCluster,
    checksum,
)
from distributed_fs.store import load_json, update_json


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        # Probing liveness with os.kill is unsafe on Windows; assume alive.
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


def _validate_file_name(file_name):
    if (not file_name or file_name in (".", "..") or "\n" in file_name
            or any(ch in file_name for ch in '/\\:*?"<>|')):
        raise DFSError("Invalid file name.")


def _invalidate_caches(file_name):
    """Remove stale copies of a file from every client cache directory."""
    if not os.path.isdir(CLIENTS_DIR):
        return
    for client in os.listdir(CLIENTS_DIR):
        path = os.path.join(CLIENTS_DIR, client, "cache", file_name)
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass


def _set_replicas(index, identifier, holders):
    if identifier in index:
        index[identifier]["replicas"] = list(holders)


class Proxy:
    def __init__(self):
        ensure_layout()
        system = load_system()
        self.system_config = {
            "storage_servers": list(system["storage_servers"]),
            "max_clients": int(system["max_clients"]),
            "cache_size": int(system["cache_size"]),
            "operation_timeout": float(system["operation_timeout"]),
            "replica_count": int(system["replica_count"]),
            "max_file_size": int(system["max_file_size"]),
        }
        self._timeout = self.system_config["operation_timeout"]
        self.storage = StorageCluster(self.system_config["storage_servers"],
                                      self.system_config["replica_count"])

    # ------------------------------------------------------------------ sessions

    def _session(self, session_id):
        record = load_json(SESSIONS_FILE, {}).get(session_id) if session_id else None
        if not record or record.get("status") != "online":
            raise DFSError("Invalid session. Please login first.")
        return record

    def login(self, username, password):
        client_id = f"client_{os.getpid()}"
        queue_path = opqueue.enqueue(client_id, "LOGIN", username)
        try:
            session_id = self._login_inner(username, password, client_id)
        except DFSError as exc:
            opqueue.mark(queue_path, "FAILED", str(exc))
            raise
        opqueue.mark(queue_path, "DONE")
        return session_id

    def _login_inner(self, username, password, client_id):
        users = load_users()
        info = users.get(username)
        if not isinstance(info, dict) or info.get("password") != password:
            log_operation(username, "LOGIN_FAILED", result="FAILURE", detail="invalid credentials")
            raise DFSError("Login failed: invalid username or password.")

        session_id = uuid.uuid4().hex
        limit = self.system_config["max_clients"]

        def mutate(sessions):
            for record in sessions.values():
                if record.get("status") == "online" and not _pid_alive(record.get("pid")):
                    record["status"] = "offline"
            active = [r for r in sessions.values() if r.get("status") == "online"]
            if len(active) >= limit:
                return False
            sessions[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "status": "online",
                "pid": os.getpid(),
                "login_time": _now(),
            }
            return True

        accepted = update_json(SESSIONS_FILE, "sessions", mutate, timeout=self._timeout)
        if not accepted:
            log_operation(username, "LOGIN_FAILED", result="FAILURE", detail="maximum clients reached")
            raise DFSError("Maximum number of clients reached.")
        log_operation(username, "LOGIN_SUCCESS", detail=f"session={session_id}")
        return session_id

    def logout(self, session_id):
        record = load_json(SESSIONS_FILE, {}).get(session_id) if session_id else None
        client_id = record.get("client_id") if record else f"client_{os.getpid()}"
        queue_path = opqueue.enqueue(client_id, "LOGOUT", session_id or "-")
        try:
            result = self._logout_inner(session_id)
        except DFSError as exc:
            opqueue.mark(queue_path, "FAILED", str(exc))
            raise
        opqueue.mark(queue_path, "DONE")
        return result

    def _logout_inner(self, session_id):
        def mutate(sessions):
            record = sessions.get(session_id)
            if not record or record.get("status") != "online":
                return None
            record["status"] = "offline"
            record["logout_time"] = _now()
            return record.get("username")

        username = update_json(SESSIONS_FILE, "sessions", mutate, timeout=self._timeout)
        if username is None:
            return False
        log_operation(username, "LOGOUT")
        return True

    # ------------------------------------------------------------ core helpers

    def _run(self, session_id, operation, target, action):
        """Validate the session, record a queue entry, run action and log the outcome."""
        record = self._session(session_id)
        queue_path = opqueue.enqueue(record["client_id"], operation, target)
        try:
            result = action(record)
        except DFSError as exc:
            opqueue.mark(queue_path, "FAILED", str(exc))
            log_operation(record["username"], operation, target, result="FAILURE", detail=str(exc))
            raise
        opqueue.mark(queue_path, "DONE")
        log_operation(record["username"], operation, target, result="SUCCESS")
        return result

    def _locate(self, username, file_name, operation):
        """Find the file (own file first, then another user's) and verify permission."""
        index = load_json(INDEX_FILE, {})
        perms = load_json(PERMISSIONS_FILE, {})
        own = f"{username}_{file_name}"
        candidates = [own] if own in index else []
        candidates += sorted(i for i, m in index.items() if m.get("name") == file_name and i != own)
        if not candidates:
            raise DFSError("File not found.")

        def allowed(identifier):
            meta = index[identifier]
            return is_allowed(perms.get(identifier, "private"),
                              meta.get("owner") == username, operation)

        chosen = next((i for i in candidates if allowed(i)), candidates[0])
        granted = allowed(chosen)
        level = perms.get(chosen, "private")
        log_operation(username, "PERMISSION_CHECK", target=chosen, permission=level,
                      result="ALLOWED" if granted else "DENIED",
                      detail=f"operation={operation}")
        if not granted:
            raise DFSError("Permission denied.")
        return chosen, index[chosen]

    def _ensure_not_busy(self, identifier):
        if is_locked(identifier, self._timeout):
            raise DFSError(FILE_BUSY_MESSAGE)

    def _update_meta(self, identifier, mutate_record):
        def mutate(index):
            if identifier not in index:
                raise DFSError("File not found.")
            mutate_record(index[identifier])
        update_json(INDEX_FILE, "index", mutate, timeout=self._timeout)

    def _heal(self, identifier, owner, good, statuses, user):
        """Recover missing or corrupt replicas from the valid copy."""
        if not any(st in (MISSING, CORRUPT) for st in statuses.values()):
            return []
        repaired = self.storage.repair(owner, identifier, good, statuses)
        holders = [s for s, st in statuses.items() if st in (OK, REPAIRED)]
        update_json(INDEX_FILE, "index",
                    lambda idx: _set_replicas(idx, identifier, holders),
                    timeout=self._timeout)
        for server in repaired:
            log_operation(user, "RECOVER_REPLICA", target=identifier, result="SUCCESS",
                          detail=f"server={server}")
        return repaired

    def _distribution(self, owner, identifier):
        result = {}
        for server in self.storage.server_names:
            if not self.storage.is_healthy(server):
                result[server] = "unavailable"
            elif os.path.isfile(self.storage.replica_path(server, owner, identifier)):
                result[server] = "ok"
            else:
                result[server] = "missing"
        return result

    # ------------------------------------------------------------- file ops

    def check_access(self, session_id, file_name, operation="read"):
        """Verify permission for an operation without performing it."""
        record = self._session(session_id)
        self._locate(record["username"], file_name, operation)

    def create_file(self, session_id, file_name, permission):
        _validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise DFSError("Invalid permission. Use one of: full, writable, readonly, private.")

        def action(record):
            username = record["username"]
            identifier = f"{username}_{file_name}"
            with ResourceLock(identifier, owner=username, timeout=self._timeout, wait=0.0,
                              busy_message=FILE_BUSY_MESSAGE):
                if identifier in load_json(INDEX_FILE, {}):
                    raise DFSError("File already exists.")
                written = self.storage.write_replicas(username, identifier, b"")
                now = _now()
                meta = {
                    "identifier": identifier,
                    "name": file_name,
                    "owner": username,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": checksum(b""),
                    "replicas": written,
                }

                def add(index):
                    if identifier in index:
                        raise DFSError("File already exists.")
                    index[identifier] = meta

                update_json(INDEX_FILE, "index", add, timeout=self._timeout)

                def set_perm(perms):
                    perms[identifier] = permission

                update_json(PERMISSIONS_FILE, "permissions", set_perm, timeout=self._timeout)
            return identifier

        return self._run(session_id, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        def action(record):
            username = record["username"]
            identifier, meta = self._locate(username, file_name, "read")
            self._ensure_not_busy(identifier)
            good, statuses = self.storage.inspect(meta["owner"], identifier, meta["checksum"])
            if good is None:
                raise DFSError("File data unavailable: no valid replica found.")
            self._heal(identifier, meta["owner"], good, statuses, username)
            try:
                return good.decode("utf-8")
            except UnicodeDecodeError:
                raise DFSError("File content is not valid text.")

        return self._run(session_id, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        limit = self.system_config["max_file_size"]

        def action(record):
            username = record["username"]
            identifier, meta = self._locate(username, file_name, "write")
            data = content.encode("utf-8")
            if len(data) > limit:
                raise DFSError(f"File too large. Maximum size is {limit // 1024}KB.")
            with ResourceLock(identifier, owner=username, timeout=self._timeout, wait=0.0,
                              busy_message=FILE_BUSY_MESSAGE):
                written = self.storage.write_replicas(meta["owner"], identifier, data)

                def update(rec):
                    rec["size"] = len(data)
                    rec["checksum"] = checksum(data)
                    rec["modified"] = _now()
                    rec["replicas"] = list(written)

                self._update_meta(identifier, update)
            _invalidate_caches(meta["name"])

        return self._run(session_id, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        def action(record):
            username = record["username"]
            identifier, meta = self._locate(username, file_name, "delete")
            with ResourceLock(identifier, owner=username, timeout=self._timeout, wait=0.0,
                              busy_message=FILE_BUSY_MESSAGE):
                self.storage.remove_replicas(meta["owner"], identifier)

                def remove(index):
                    index.pop(identifier, None)

                update_json(INDEX_FILE, "index", remove, timeout=self._timeout)

                def remove_perm(perms):
                    perms.pop(identifier, None)

                update_json(PERMISSIONS_FILE, "permissions", remove_perm, timeout=self._timeout)
            _invalidate_caches(meta["name"])

        return self._run(session_id, "DELETE_FILE", file_name, action)

    def search(self, session_id, keyword):
        def action(record):
            username = record["username"]
            kw = keyword.lower()
            index = load_json(INDEX_FILE, {})
            perms = load_json(PERMISSIONS_FILE, {})
            found = {}
            for identifier, meta in sorted(index.items()):
                if kw not in identifier.lower() and kw not in str(meta.get("name", "")).lower():
                    continue
                level = perms.get(identifier, "private")
                if not is_allowed(level, meta.get("owner") == username, "read"):
                    continue
                found[identifier] = {
                    "identifier": identifier,
                    "name": meta.get("name"),
                    "owner": meta.get("owner"),
                    "permission": level,
                    "locations": [],
                    "cached": False,
                }
            # Physical scan of all storage servers.
            for server in self.storage.server_names:
                if not self.storage.is_healthy(server):
                    continue
                base = self.storage.server_dir(server)
                for owner_dir in os.listdir(base):
                    owner_path = os.path.join(base, owner_dir)
                    if not os.path.isdir(owner_path):
                        continue
                    for fname in os.listdir(owner_path):
                        if fname in found and server not in found[fname]["locations"]:
                            found[fname]["locations"].append(server)
            # Local cache of the calling client.
            cache_dir = os.path.join(CLIENTS_DIR, record["client_id"], "cache")
            cached = set(os.listdir(cache_dir)) if os.path.isdir(cache_dir) else set()
            known_names = set()
            for entry in found.values():
                entry["cached"] = entry["name"] in cached
                known_names.add(entry["name"])
            results = [found[i] for i in sorted(found)]
            for cname in sorted(cached):
                if kw in cname.lower() and cname not in known_names:
                    results.append({
                        "identifier": None,
                        "name": cname,
                        "owner": None,
                        "permission": None,
                        "locations": ["cache"],
                        "cached": True,
                    })
            return results

        return self._run(session_id, "SEARCH", keyword, action)

    def list_files(self, session_id, target_user=None):
        def action(record):
            username = record["username"]
            owner = target_user or username
            index = load_json(INDEX_FILE, {})
            perms = load_json(PERMISSIONS_FILE, {})
            rows = []
            for identifier, meta in sorted(index.items()):
                if meta.get("owner") != owner:
                    continue
                level = perms.get(identifier, "private")
                if not is_allowed(level, meta.get("owner") == username, "read"):
                    continue
                rows.append({
                    "identifier": identifier,
                    "name": meta.get("name"),
                    "owner": owner,
                    "permission": level,
                    "size": meta.get("size", 0),
                    "distribution": self._distribution(owner, identifier),
                })
            return rows

        return self._run(session_id, "LIST_FILES", target_user or "-", action)

    # ------------------------------------------------------ system operations

    def integrity_check(self):
        index = load_json(INDEX_FILE, {})
        results = []
        for identifier in sorted(index):
            meta = index[identifier]
            good, statuses = self.storage.inspect(meta["owner"], identifier, meta["checksum"])
            repaired = []
            if good is None:
                status = "LOST"
            else:
                repaired = self._heal(identifier, meta["owner"], good, statuses, "system")
                if any(st == UNAVAILABLE for st in statuses.values()):
                    status = "DEGRADED"
                elif repaired:
                    status = "RECOVERED"
                else:
                    status = "CONSISTENT"
            results.append({
                "identifier": identifier,
                "name": meta.get("name"),
                "owner": meta.get("owner"),
                "status": status,
                "replicas": dict(statuses),
                "repaired": repaired,
            })
            log_operation("system", "INTEGRITY_CHECK", target=identifier, result=status)
        return results

    def status(self):
        sessions = load_json(SESSIONS_FILE, {})
        active = [
            {
                "client_id": r.get("client_id"),
                "username": r.get("username"),
                "login_time": r.get("login_time"),
            }
            for r in sessions.values()
            if r.get("status") == "online" and _pid_alive(r.get("pid"))
        ]
        index = load_json(INDEX_FILE, {})
        files = [
            {"identifier": i, "owner": m.get("owner"), "replicas": list(m.get("replicas", []))}
            for i, m in sorted(index.items())
        ]
        return {
            "active_clients": active,
            "max_clients": self.system_config["max_clients"],
            "storage_servers": self.storage.health_report(),
            "files": files,
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.system_config["storage_servers"]),
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
            "replica_count": self.system_config["replica_count"],
            "max_file_size": self.system_config["max_file_size"],
        }

    def initialize(self):
        ensure_layout()
        log_operation("system", "INIT")
        return "System initialized."

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); configuration is preserved."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            clear_directory(directory)
        ensure_layout()
        update_json(PERMISSIONS_FILE, "permissions", lambda perms: perms.clear(),
                    timeout=self._timeout)
        return "System cleaned up."
