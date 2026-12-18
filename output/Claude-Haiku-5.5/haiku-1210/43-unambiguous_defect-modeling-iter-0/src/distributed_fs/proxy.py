"""Proxy server: authentication, sessions, permissions, replication and recovery."""
import datetime
import os
import shutil
import uuid

from distributed_fs import operation_log as oplog
from distributed_fs import paths
from distributed_fs.config_store import ensure_default_config, load_system_config, load_users
from distributed_fs.errors import ProxyError
from distributed_fs.file_lock import FileLock
from distributed_fs.json_store import LockedJsonStore
from distributed_fs.op_queue import OperationQueue
from distributed_fs.permissions import DEFAULT_PERMISSION, PERMISSION_LEVELS, is_allowed, verify_access
from distributed_fs.storage_manager import CONSISTENT, StorageManager, sha256_hex

BUSY_MESSAGE = "File is being written by another process. Please retry later."


def make_file_id(owner, file_name):
    return f"{owner}_{file_name}"


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _valid_name(name):
    if not name or name in (".", ".."):
        return False
    if any(sep in name for sep in ("/", "\\", os.sep)):
        return False
    return all(ord(ch) >= 32 for ch in name)


def _pid_alive(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


class Proxy:
    def __init__(self):
        paths.ensure_base_dirs()
        ensure_default_config()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageManager(paths.SERVERS_DIR, self.system_config["storage_servers"])
        self.sessions = LockedJsonStore(paths.SESSIONS_FILE, "sessions", self.timeout)
        self.permissions = LockedJsonStore(paths.PERMISSIONS_FILE, "permissions", self.timeout)
        self.metadata = LockedJsonStore(paths.METADATA_FILE, "metadata", self.timeout)
        self.queue = OperationQueue(paths.TEMP_DIR)

    # ------------------------------------------------------------------ helpers
    def _file_lock(self, file_id):
        return FileLock(f"file_{file_id}", owner=str(os.getpid()), timeout=self.timeout)

    def _get_session(self, session_id):
        if not session_id:
            raise ProxyError("Please login first.", 401)
        session = self.sessions.read().get(session_id)
        if not session or session.get("login_status") != "online":
            raise ProxyError("Please login first.", 401)
        return session

    @staticmethod
    def _prune_sessions(data):
        for session_id in list(data):
            if not _pid_alive(int(data[session_id].get("pid", 0))):
                del data[session_id]

    def _level(self, file_id):
        return self.permissions.read().get(file_id, DEFAULT_PERMISSION)

    def _find_record(self, user, file_name):
        records = self.metadata.read()
        own = records.get(make_file_id(user, file_name))
        if own is not None and own.get("file_name") == file_name:
            return own
        for file_id in sorted(records):
            if records[file_id].get("file_name") == file_name:
                return records[file_id]
        raise ProxyError("File not found.", 404)

    def _update_replicas(self, file_id, replicas):
        def update(records):
            if file_id in records:
                records[file_id]["replicas"] = replicas
        self.metadata.transact(update)

    def _store(self, owner, file_name, file_id, data, permission=None):
        written, errors = self.storage.write_replicas(owner, file_id, data)
        if not written:
            raise ProxyError("All storage servers are unavailable.", 503)
        if errors:
            oplog.log_operation(owner, "REPLICA_DEGRADED", file_name, f"FAILED: {errors}")
        checksum = sha256_hex(data)

        def upsert(records):
            record = records.get(file_id) or {
                "file_id": file_id,
                "file_name": file_name,
                "owner": owner,
                "created_at": _now(),
            }
            record.update({
                "size": len(data),
                "checksum": checksum,
                "replicas": written,
                "modified_at": _now(),
            })
            records[file_id] = record

        self.metadata.transact(upsert)

        if permission is not None:
            def set_level(perms):
                perms[file_id] = permission
            self.permissions.transact(set_level)

    def _read_with_recovery(self, record):
        owner = record["owner"]
        file_id = record["file_id"]
        checksum = record["checksum"]
        data, _ = self.storage.read_valid(owner, file_id, checksum)
        if data is None:
            raise ProxyError("No valid replica available for this file.", 503)
        repaired, statuses = self.storage.recover(owner, file_id, checksum, data)
        consistent = sorted(s for s, status in statuses.items() if status == CONSISTENT)
        if repaired:
            oplog.log_operation(owner, "RECOVER_REPLICA", record["file_name"],
                                f"SUCCESS: restored on {', '.join(repaired)}")
        if consistent != sorted(record.get("replicas", [])):
            self._update_replicas(file_id, consistent)
        return data

    def _run_op(self, session, op_type, target, params, func):
        """Execute a file operation with an operation-queue record and an operation log entry."""
        user = session["username"]
        queue_path = self.queue.enqueue(session["client_id"], op_type, params)
        try:
            result = func()
        except ProxyError as exc:
            self.queue.complete(queue_path, exc.status_code, exc.message)
            oplog.log_operation(user, op_type, target, f"FAILED: {exc.message}")
            raise
        except OSError as exc:
            message = f"System error: {exc}"
            self.queue.complete(queue_path, 500, message)
            oplog.log_operation(user, op_type, target, f"FAILED: {message}")
            raise ProxyError(message, 500) from exc
        self.queue.complete(queue_path, 200, "OK")
        oplog.log_operation(user, op_type, target, "SUCCESS")
        return result

    # ------------------------------------------------------------ sessions
    def login(self, username, password, client_id):
        if load_users().get(username) != password:
            oplog.log_operation(username, "LOGIN_FAILED", None, "FAILED: invalid credentials")
            raise ProxyError("Invalid username or password.", 401)

        def add_session(data):
            self._prune_sessions(data)
            active = [s for s in data.values() if s.get("login_status") == "online"]
            if len(active) >= self.max_clients:
                raise ProxyError("Maximum number of clients reached.", 503)
            session_id = uuid.uuid4().hex
            data[session_id] = {
                "session_id": session_id,
                "client_id": client_id,
                "username": username,
                "login_status": "online",
                "login_time": _now(),
                "pid": os.getpid(),
            }
            return session_id

        session_id = self.sessions.transact(add_session)
        oplog.log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._get_session(session_id)
        self.sessions.transact(lambda data: data.pop(session_id, None))
        oplog.log_operation(session["username"], "LOGOUT", None, "SUCCESS")

    # ------------------------------------------------------------ file operations
    def create_file(self, session_id, file_name, permission):
        session = self._get_session(session_id)
        return self._run_op(session, "CREATE_FILE", file_name,
                            {"file_name": file_name, "permission": permission},
                            lambda: self._create_impl(session, file_name, permission))

    def _create_impl(self, session, file_name, permission):
        user = session["username"]
        if not _valid_name(file_name):
            raise ProxyError("Invalid file name.", 400)
        if permission not in PERMISSION_LEVELS:
            raise ProxyError("Invalid permission level. Use full, writable, readonly or private.", 400)
        file_id = make_file_id(user, file_name)
        lock = self._file_lock(file_id)
        if not lock.acquire():
            raise ProxyError(BUSY_MESSAGE, 409)
        try:
            if file_id in self.metadata.read():
                raise ProxyError("File already exists.", 409)
            self._store(user, file_name, file_id, b"", permission)
        finally:
            lock.release()

    def read_file(self, session_id, file_name):
        session = self._get_session(session_id)
        return self._run_op(session, "READ_FILE", file_name, {"file_name": file_name},
                            lambda: self._read_impl(session, file_name))

    def _read_impl(self, session, file_name):
        user = session["username"]
        record = self._find_record(user, file_name)
        level = self._level(record["file_id"])
        verify_access("read", user, record["owner"], level, record["file_name"])
        data = self._read_with_recovery(record)
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._get_session(session_id)
        return self._run_op(session, "WRITE_FILE", file_name, {"file_name": file_name},
                            lambda: self._write_impl(session, file_name, content))

    def _write_impl(self, session, file_name, content):
        user = session["username"]
        record = self._find_record(user, file_name)
        level = self._level(record["file_id"])
        verify_access("write", user, record["owner"], level, record["file_name"])
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise ProxyError("File exceeds the 500KB size limit.", 413)
        lock = self._file_lock(record["file_id"])
        if not lock.acquire():
            raise ProxyError(BUSY_MESSAGE, 409)
        try:
            self._store(record["owner"], record["file_name"], record["file_id"], data)
        finally:
            lock.release()

    def delete_file(self, session_id, file_name):
        session = self._get_session(session_id)
        return self._run_op(session, "DELETE_FILE", file_name, {"file_name": file_name},
                            lambda: self._delete_impl(session, file_name))

    def _delete_impl(self, session, file_name):
        user = session["username"]
        record = self._find_record(user, file_name)
        level = self._level(record["file_id"])
        verify_access("delete", user, record["owner"], level, record["file_name"])
        file_id = record["file_id"]
        lock = self._file_lock(file_id)
        if not lock.acquire():
            raise ProxyError(BUSY_MESSAGE, 409)
        try:
            self.storage.remove_replicas(record["owner"], file_id)
            self.metadata.transact(lambda records: records.pop(file_id, None))
            self.permissions.transact(lambda perms: perms.pop(file_id, None))
        finally:
            lock.release()

    def file_info(self, session_id, file_name):
        session = self._get_session(session_id)
        user = session["username"]
        record = self._find_record(user, file_name)
        level = self._level(record["file_id"])
        verify_access("read", user, record["owner"], level, record["file_name"])
        return {
            "file_name": record["file_name"],
            "owner": record["owner"],
            "permission": level,
            "size": record.get("size", 0),
            "created_at": record.get("created_at", "-"),
            "modified_at": record.get("modified_at", "-"),
            "replicas": list(record.get("replicas", [])),
        }

    def search_files(self, session_id, keyword):
        session = self._get_session(session_id)
        user = session["username"]
        needle = keyword.lower()
        perms = self.permissions.read()
        records = self.metadata.read()
        found = {}
        for file_id, record in records.items():
            if needle not in record["file_name"].lower():
                continue
            level = perms.get(file_id, DEFAULT_PERMISSION)
            if not is_allowed("read", user, record["owner"], level):
                continue
            found[file_id] = {
                "file_name": record["file_name"],
                "owner": record["owner"],
                "permission": level,
                "locations": [],
            }
        for server, _owner, file_id in self.storage.scan_files():
            if file_id in found and server not in found[file_id]["locations"]:
                found[file_id]["locations"].append(server)
        return sorted(found.values(), key=lambda item: (item["file_name"], item["owner"]))

    def list_files(self, session_id, target_user=None):
        session = self._get_session(session_id)
        user = session["username"]
        owner_name = target_user or user
        if owner_name not in load_users():
            raise ProxyError(f"Unknown user: {owner_name}.", 404)
        perms = self.permissions.read()
        records = self.metadata.read()
        rows = []
        for file_id in sorted(records):
            record = records[file_id]
            if record["owner"] != owner_name:
                continue
            level = perms.get(file_id, DEFAULT_PERMISSION)
            if not is_allowed("read", user, owner_name, level):
                continue
            distribution = {
                server: os.path.isfile(self.storage.replica_path(server, owner_name, file_id))
                for server in self.storage.server_names
            }
            rows.append({
                "file_name": record["file_name"],
                "owner": owner_name,
                "permission": level,
                "size": record.get("size", 0),
                "replicas": distribution,
            })
        return rows

    # ------------------------------------------------------------ system operations
    def integrity_check(self):
        results = []
        records = self.metadata.read()
        for file_id in sorted(records):
            record = records[file_id]
            owner = record["owner"]
            checksum = record["checksum"]
            before = self.storage.check_replicas(owner, file_id, checksum)
            if all(status == CONSISTENT for status in before.values()):
                overall = "CONSISTENT"
            else:
                data, _ = self.storage.read_valid(owner, file_id, checksum)
                if data is None:
                    overall = "LOST"
                else:
                    _repaired, after = self.storage.recover(owner, file_id, checksum, data)
                    overall = "RECOVERED" if all(s == CONSISTENT for s in after.values()) else "DEGRADED"
                    consistent = sorted(s for s, st in after.items() if st == CONSISTENT)
                    self._update_replicas(file_id, consistent)
            results.append({
                "file_name": record["file_name"],
                "owner": owner,
                "statuses": before,
                "overall": overall,
            })
        return results

    def status(self):
        active = []
        for session in self.sessions.read().values():
            if session.get("login_status") == "online" and _pid_alive(int(session.get("pid", 0))):
                active.append({
                    "session_id": session["session_id"],
                    "client_id": session["client_id"],
                    "username": session["username"],
                    "login_time": session["login_time"],
                })
        active.sort(key=lambda item: item["login_time"])

        health = self.storage.health()
        counts = {server: 0 for server in self.storage.server_names}
        for server, _owner, _file_id in self.storage.scan_files():
            counts[server] = counts.get(server, 0) + 1
        servers = [
            {
                "name": server,
                "status": health[server],
                "path": self.storage.server_root(server),
                "files": counts.get(server, 0),
            }
            for server in self.storage.server_names
        ]
        return {
            "active_clients": active,
            "max_clients": self.max_clients,
            "storage_servers": servers,
            "total_files": len(self.metadata.read()),
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "storage_servers": list(self.storage.server_names),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.system_config["operation_timeout"]),
            "max_file_size": self.max_file_size,
        }

    def init_system(self):
        paths.ensure_base_dirs()
        ensure_default_config()

    def cleanup_system(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            os.makedirs(directory, exist_ok=True)
            for entry in os.listdir(directory):
                full_path = os.path.join(directory, entry)
                if os.path.isdir(full_path) and not os.path.islink(full_path):
                    shutil.rmtree(full_path, ignore_errors=True)
                else:
                    try:
                        os.remove(full_path)
                    except OSError:
                        pass
        paths.ensure_base_dirs()
