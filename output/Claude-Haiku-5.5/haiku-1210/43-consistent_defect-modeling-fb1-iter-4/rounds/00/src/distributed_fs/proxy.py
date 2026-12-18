"""Proxy server: authentication, sessions, permission checks, file operations,
concurrency control, replication and integrity management."""
import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs import op_queue, oplog, paths, settings
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.permissions import check_access, is_allowed, normalize_level
from distributed_fs.session_store import SessionStore
from distributed_fs.storage import StorageManager, sha256_text

INDEX_FILE = os.path.join(paths.SERVERS_DIR, "index.json")
BUSY_MESSAGE = "File is being written by another process, please retry later."
SYSTEM_BUSY = "System busy, please retry later."
INVALID_NAME_CHARS = set('/\\:*?"<>|')
READ_RETRIES = 40
READ_RETRY_DELAY = 0.05


def validate_file_name(file_name):
    if (not file_name or len(file_name) > 200 or file_name in (".", "..")
            or file_name != file_name.strip()
            or any(ch in INVALID_NAME_CHARS or ord(ch) < 32 for ch in file_name)):
        raise FSError("Invalid file name.")
    return file_name


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _clear_directory(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        try:
            if os.path.isdir(full) and not os.path.islink(full):
                shutil.rmtree(full)
            else:
                os.remove(full)
        except OSError:
            pass


class Proxy:
    def __init__(self):
        paths.ensure_dirs()
        settings.ensure_default_users()
        self.system_config = settings.load_system_config()
        self.timeout = int(self.system_config.get("operation_timeout", 60))
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionStore(self.system_config["max_clients"], self.timeout)

    # ------------------------------------------------------------ helpers
    @contextmanager
    def _lock(self, resource, owner, wait=0.0, busy_message=SYSTEM_BUSY):
        lock = FileLock(resource, owner, self.timeout)
        if not lock.acquire(wait):
            raise FSError(busy_message)
        try:
            yield
        finally:
            lock.release()

    def _meta(self, owner):
        return self._lock("metadata", owner, wait=5.0)

    def _load_index(self):
        data = settings.read_json(INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def _save_index(self, index):
        settings.write_json(INDEX_FILE, index)

    def _level(self, fid):
        return settings.load_permissions().get(fid, "private")

    def _lookup(self, user, file_name):
        """Own file first, otherwise another user's file with the same name."""
        index = self._load_index()
        own_id = f"{user}_{file_name}"
        if own_id in index:
            return own_id, index[own_id]
        for fid in sorted(index):
            if index[fid].get("file_name") == file_name:
                return fid, index[fid]
        raise FSError("File not found.")

    def _read_consistent(self, user, fid):
        """Return (content, recovered). Repairs replicas when possible."""
        for _ in range(READ_RETRIES):
            index = self._load_index()
            if fid not in index:
                raise FSError("File not found.")
            entry = index[fid]
            status = self.storage.replica_status(fid, entry)
            content = self.storage.find_good(fid, entry, status)
            if content is not None and all(v == "ok" for v in status.values()):
                return content, False
            if content is not None:
                lock = FileLock(f"file_{fid}", user, self.timeout)
                if not lock.acquire(0):
                    # A writer is active; the valid copy we found is still consistent.
                    return content, False
                try:
                    index = self._load_index()
                    if fid not in index:
                        raise FSError("File not found.")
                    entry = index[fid]
                    status = self.storage.replica_status(fid, entry)
                    content = self.storage.find_good(fid, entry, status)
                    if content is not None:
                        self.storage.repair(fid, entry, content, status)
                        return content, True
                finally:
                    lock.release()
            time.sleep(READ_RETRY_DELAY)
        raise FSError("No valid replica available for this file.")

    def get_session(self, session_id):
        return self.sessions.get_session(session_id)

    # --------------------------------------------------- authentication
    def login(self, username, password):
        users = settings.load_users()
        record = users.get(username)
        if record is None:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "-", "User does not exist")
            raise FSError("Login failed: user does not exist.")
        expected = record.get("password") if isinstance(record, dict) else record
        if expected != password:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "-", "Incorrect password")
            raise FSError("Login failed: incorrect password.")
        try:
            session_id = self.sessions.create_session(username)
        except FSError as exc:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "-", str(exc))
            raise
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get_session(session_id)
        self.sessions.remove_session(session_id)
        oplog.log_operation(session["username"], "LOGOUT", "-", "-", "SUCCESS")
        return session["username"]

    # ------------------------------------------------------ file operations
    def create_file(self, session_id, file_name, permission):
        session = self.get_session(session_id)
        user = session["username"]
        level = "-"
        try:
            validate_file_name(file_name)
            level = normalize_level(permission)
            if level is None:
                raise FSError("Invalid permission. Use writable, readonly, private, or full.")
            fid = f"{user}_{file_name}"
            with self._meta(user):
                index = self._load_index()
                if fid in index:
                    raise FSError("File already exists.")
                self.storage.write_replicas(fid, user, "")
                now = _now()
                index[fid] = {"file_name": file_name, "owner": user, "size": 0,
                              "sha256": sha256_text(""), "created": now, "modified": now}
                self._save_index(index)
                perms = settings.load_permissions()
                perms[fid] = level
                settings.save_permissions(perms)
                op_queue.record(fid, session["client_id"], "CREATE_FILE", time.time(), "completed")
        except FSError as exc:
            oplog.log_operation(user, "CREATE_FILE", file_name, level, f"FAILED: {exc}")
            raise
        oplog.log_operation(user, "CREATE_FILE", file_name, level, "SUCCESS")

    def read_file(self, session_id, file_name):
        session = self.get_session(session_id)
        user = session["username"]
        level = "-"
        try:
            fid, entry = self._lookup(user, file_name)
            level = self._level(fid)
            if not check_access(user, entry["owner"], file_name, level, "read"):
                raise FSError("Permission denied.")
            content, recovered = self._read_consistent(user, fid)
        except FSError as exc:
            oplog.log_operation(user, "READ_FILE", file_name, level, f"FAILED: {exc}")
            raise
        oplog.log_operation(user, "READ_FILE", file_name, level,
                            "SUCCESS (replica recovered)" if recovered else "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        session = self.get_session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        level = "-"
        try:
            validate_file_name(file_name)
            if len(content.encode("utf-8")) > int(self.system_config["max_file_size"]):
                raise FSError("File content exceeds the 500KB limit.")
            fid, entry = self._lookup(user, file_name)
            level = self._level(fid)
            if not check_access(user, entry["owner"], file_name, level, "write"):
                raise FSError("Permission denied.")
            started = time.time()
            with self._lock(f"file_{fid}", client_id, busy_message=BUSY_MESSAGE):
                self.storage.write_replicas(fid, entry["owner"], content)
                with self._meta(client_id):
                    index = self._load_index()
                    if fid in index:
                        index[fid].update({
                            "size": len(content.encode("utf-8")),
                            "sha256": sha256_text(content),
                            "modified": _now(),
                        })
                        self._save_index(index)
                    op_queue.record(fid, client_id, "WRITE_FILE", started, "completed")
        except FSError as exc:
            oplog.log_operation(user, "WRITE_FILE", file_name, level, f"FAILED: {exc}")
            raise
        oplog.log_operation(user, "WRITE_FILE", file_name, level, "SUCCESS")

    def delete_file(self, session_id, file_name):
        session = self.get_session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        level = "-"
        try:
            fid, entry = self._lookup(user, file_name)
            level = self._level(fid)
            if not check_access(user, entry["owner"], file_name, level, "delete"):
                raise FSError("Permission denied.")
            with self._lock(f"file_{fid}", client_id, busy_message=BUSY_MESSAGE):
                self.storage.remove_replicas(fid, entry["owner"])
                with self._meta(client_id):
                    index = self._load_index()
                    index.pop(fid, None)
                    self._save_index(index)
                    perms = settings.load_permissions()
                    perms.pop(fid, None)
                    settings.save_permissions(perms)
                    op_queue.record(fid, client_id, "DELETE_FILE", time.time(), "completed")
        except FSError as exc:
            oplog.log_operation(user, "DELETE_FILE", file_name, level, f"FAILED: {exc}")
            raise
        oplog.log_operation(user, "DELETE_FILE", file_name, level, "SUCCESS")

    def search_files(self, session_id, keyword):
        session = self.get_session(session_id)
        user = session["username"]
        needle = keyword.lower()
        index = self._load_index()
        locations = self.storage.scan_locations()
        results = []
        for fid in sorted(index):
            entry = index[fid]
            name = entry.get("file_name", "")
            if needle not in name.lower():
                continue
            if not is_allowed(self._level(fid), "read", user, entry["owner"]):
                continue
            results.append({
                "file_id": fid,
                "file_name": name,
                "owner": entry["owner"],
                "locations": locations.get(fid, []),
            })
        oplog.log_operation(user, "SEARCH_FILE", keyword, "-",
                            f"SUCCESS: {len(results)} match(es)")
        return results

    def list_files(self, session_id, target_user):
        session = self.get_session(session_id)
        user = session["username"]
        if target_user not in settings.load_users():
            raise FSError(f"Unknown user: {target_user}")
        index = self._load_index()
        locations = self.storage.scan_locations()
        results = []
        for fid in sorted(index):
            entry = index[fid]
            if entry.get("owner") != target_user:
                continue
            results.append({
                "file_id": fid,
                "file_name": entry.get("file_name", fid),
                "owner": target_user,
                "permission": self._level(fid),
                "size": entry.get("size", 0),
                "locations": locations.get(fid, []),
            })
        oplog.log_operation(user, "LIST_FILES", target_user, "-", f"SUCCESS: {len(results)} file(s)")
        return results

    # ------------------------------------------------- integrity and status
    def integrity_check(self):
        report = []
        for fid in sorted(self._load_index()):
            try:
                with self._lock(f"file_{fid}", "system", wait=5.0, busy_message=BUSY_MESSAGE):
                    index = self._load_index()
                    if fid not in index:
                        continue
                    entry = index[fid]
                    before = self.storage.replica_status(fid, entry)
                    good = self.storage.find_good(fid, entry, before)
                    if all(v == "ok" for v in before.values()):
                        after, consistent = before, True
                    elif good is None:
                        after, consistent = before, False
                    else:
                        self.storage.repair(fid, entry, good, before)
                        after = self.storage.replica_status(fid, entry)
                        consistent = all(v == "ok" for v in after.values())
                    report.append({"file_id": fid, "file_name": entry.get("file_name", fid),
                                   "before": before, "after": after,
                                   "consistent": consistent, "error": None})
            except FSError as exc:
                report.append({"file_id": fid, "file_name": fid, "before": {}, "after": {},
                               "consistent": False, "error": str(exc)})
        oplog.log_operation("system", "INTEGRITY_CHECK", "-", "-",
                            f"SUCCESS: {len(report)} file(s) checked")
        return report

    def system_status(self):
        sessions = self.sessions.active_sessions()
        index = self._load_index()
        locations = self.storage.scan_locations()
        servers = []
        for server in self.storage.servers:
            servers.append({
                "name": server,
                "status": "ONLINE" if self.storage.is_online(server) else "OFFLINE",
                "files": self.storage.count_files(server),
            })
        distribution = {fid: locations.get(fid, []) for fid in sorted(index)}
        return {
            "active_sessions": len(sessions),
            "max_clients": self.sessions.max_clients,
            "sessions": [{"username": s.get("username"), "client_id": s.get("client_id")}
                         for s in sessions],
            "servers": servers,
            "file_count": len(index),
            "distribution": distribution,
        }

    # ------------------------------------------------------ system management
    def init_system(self):
        paths.ensure_dirs()
        settings.ensure_default_users()

    def cleanup_data(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(directory)
        paths.ensure_dirs()
