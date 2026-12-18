"""Proxy server: authentication, permissions, concurrency control, and routing
of file operations to the storage servers."""
import os
import re
import shutil
from datetime import datetime

from distributed_fs import config_store, locks, oplog, paths, permissions
from distributed_fs.config_store import write_json
from distributed_fs.errors import FSError
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster

NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
BUSY_MESSAGE = "File is being written by another process, please retry later."


class Proxy:
    def __init__(self):
        config_store.ensure_layout()
        config = config_store.load_system_config()
        self.system_config = {
            "cache_size": int(config["cache_capacity"]),
            "max_clients": int(config["max_clients"]),
            "operation_timeout": int(config["operation_timeout"]),
            "max_file_size": int(config["max_file_size"]),
            "storage_servers": list(config["storage_servers"]),
        }
        self.lock_timeout = self.system_config["operation_timeout"]
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config["max_clients"], self.lock_timeout)

    # ----- helpers ----------------------------------------------------------
    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in. Please login first.")
        return session

    @staticmethod
    def _validate_name(file_name):
        if (not file_name or not NAME_PATTERN.match(file_name)
                or file_name in (".", "..") or file_name.endswith(".meta")):
            raise FSError("Invalid file name.")

    def _index(self):
        return self.storage.list_metadata()

    @staticmethod
    def _own_meta(username, file_name, index):
        for meta in index.values():
            if meta["owner"] == username and meta["file_name"] == file_name:
                return meta
        return None

    def _resolve(self, username, file_name):
        """Own file first, otherwise another user's file with the same name."""
        index = self._index()
        own = self._own_meta(username, file_name, index)
        if own is not None:
            return own
        others = sorted((m for m in index.values() if m["file_name"] == file_name),
                        key=lambda m: m["file_id"])
        return others[0] if others else None

    def _lock(self, file_id, owner):
        return locks.held(f"file_{file_id}", owner, wait=0.0, timeout=self.lock_timeout)

    def _authorize(self, username, meta, operation):
        is_owner = meta["owner"] == username
        allowed = permissions.is_allowed(operation, meta["permission"], is_owner)
        oplog.log_entry(username, "PERMISSION_CHECK", meta["file_name"], meta["permission"],
                        f"{operation.upper()} {'GRANTED' if allowed else 'DENIED'}")
        if not allowed:
            raise FSError("Permission denied.")

    def _enqueue(self, file_id, client_id, operation, username):
        """Record the request in the per-file operation queue file (kept in temp/)."""
        path = os.path.join(paths.TEMP_DIR, f"queue_{file_id}.queue")
        entries = config_store.read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append({
            "client_id": client_id,
            "user_id": username,
            "operation": operation,
            "timestamp": datetime.now().isoformat(timespec="milliseconds"),
        })
        write_json(path, entries[-50:])

    # ----- session operations ----------------------------------------------
    def login(self, username, password, client_id):
        users = config_store.load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            oplog.log_entry(username, "LOGIN_FAILED", "-", "-", "Invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.create(username, client_id)
        except FSError as exc:
            oplog.log_entry(username, "LOGIN_FAILED", "-", "-", str(exc))
            raise
        oplog.log_entry(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.remove(session_id)
        if session is None:
            raise FSError("Not logged in. Please login first.")
        shutil.rmtree(os.path.join(paths.CLIENTS_DIR, session["client_id"]), ignore_errors=True)
        oplog.log_entry(session["username"], "LOGOUT", "-", "-", "SUCCESS")
        return "Logged out successfully."

    def check_access(self, session_id, file_name, operation):
        session = self._session(session_id)
        username = session["username"]
        meta = self._resolve(username, file_name)
        if meta is None:
            raise FSError("File not found.")
        self._authorize(username, meta, operation)

    # ----- file operations --------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        self._validate_name(file_name)
        level = permissions.normalize_level(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, or private.")
        file_id = f"{username}_{file_name}"
        with self._lock(file_id, username) as acquired:
            if not acquired:
                raise FSError(BUSY_MESSAGE)
            if self._own_meta(username, file_name, self._index()) is not None:
                raise FSError("File already exists.")
            self._enqueue(file_id, session["client_id"], "CREATE_FILE", username)
            meta = {
                "file_id": file_id,
                "owner": username,
                "file_name": file_name,
                "permission": level,
                "created": datetime.now().isoformat(timespec="seconds"),
                "size": 0,
            }
            self.storage.write_content(meta, "")
        oplog.log_entry(username, "CREATE_FILE", file_name, level, "SUCCESS")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        meta = self._resolve(username, file_name)
        if meta is None:
            oplog.log_entry(username, "READ_FILE", file_name, "-", "NOT_FOUND")
            raise FSError("File not found.")
        self._authorize(username, meta, "read")
        if len(self.storage.locate(meta)) < len(self.storage.server_ids):
            recovered = self.storage.recover(meta)
            if recovered:
                oplog.log_entry(username, "RECOVER_REPLICA", file_name, meta["permission"],
                                "RECOVERED " + ",".join(recovered))
        content = self.storage.read_content(meta)
        oplog.log_entry(username, "READ_FILE", file_name, meta["permission"], "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        meta = self._resolve(username, file_name)
        if meta is None:
            raise FSError("File not found.")
        self._authorize(username, meta, "write")
        if len(content.encode("utf-8")) > self.system_config["max_file_size"]:
            raise FSError("File exceeds maximum size of 500KB.")
        with self._lock(meta["file_id"], username) as acquired:
            if not acquired:
                raise FSError(BUSY_MESSAGE)
            self._enqueue(meta["file_id"], session["client_id"], "WRITE_FILE", username)
            self.storage.write_content(meta, content)
        oplog.log_entry(username, "WRITE_FILE", file_name, meta["permission"], "SUCCESS")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        meta = self._resolve(username, file_name)
        if meta is None:
            raise FSError("File not found.")
        self._authorize(username, meta, "delete")
        with self._lock(meta["file_id"], username) as acquired:
            if not acquired:
                raise FSError(BUSY_MESSAGE)
            self._enqueue(meta["file_id"], session["client_id"], "DELETE_FILE", username)
            self.storage.delete_copies(meta)
        oplog.log_entry(username, "DELETE_FILE", file_name, meta["permission"], "SUCCESS")
        return "File deleted successfully."

    def search(self, session_id, keyword):
        session = self._session(session_id)
        username = session["username"]
        keyword_l = keyword.lower()
        results = []
        for meta in sorted(self._index().values(), key=lambda m: m["file_id"]):
            if keyword_l in meta["file_name"].lower():
                locations = self.storage.locate(meta)
                results.append(
                    f"{meta['file_name']} (owner: {meta['owner']}, permission: {meta['permission']}, "
                    f"locations: {', '.join(locations) or 'none'})")
        oplog.log_entry(username, "SEARCH_FILE", keyword, "-", f"{len(results)} matches")
        return results

    def list_files(self, session_id):
        session = self._session(session_id)
        username = session["username"]
        lines = []
        owned = [m for m in self._index().values() if m["owner"] == username]
        for meta in sorted(owned, key=lambda m: m["file_name"]):
            status = self.storage.replica_status(meta)
            distribution = ", ".join(f"{sid}={st}" for sid, st in status.items())
            lines.append(f"{meta['file_name']} | permission: {meta['permission']} | "
                         f"size: {meta['size']} bytes | replicas: {distribution}")
        return lines

    # ----- system operations ------------------------------------------------
    def integrity_check(self):
        index = self._index()
        if not index:
            return []
        lines = []
        for meta in sorted(index.values(), key=lambda m: m["file_id"]):
            status = self.storage.replica_status(meta)
            summary = ", ".join(f"{sid}={st}" for sid, st in status.items())
            if all(st == "consistent" for st in status.values()):
                result = "OK"
            else:
                recovered = self.storage.recover(meta)
                if recovered:
                    result = f"REPAIRED (recovered: {', '.join(recovered)})"
                else:
                    result = "DAMAGED (no valid copy)"
            lines.append(f"{meta['file_id']}: {result} | replicas: {summary}")
        oplog.log_entry("system", "INTEGRITY_CHECK", "-", "-", f"{len(index)} files checked")
        return lines

    def status(self):
        index = self._index()
        metas = list(index.values())
        lines = [f"Active Sessions: {self.sessions.active_count()} / {self.system_config['max_clients']}",
                 "Storage Servers:"]
        for sid in self.system_config["storage_servers"]:
            healthy = self.storage.is_healthy(sid)
            count = len(self.storage.files_on(sid, metas))
            lines.append(f"  {sid}: {'online' if healthy else 'offline'} ({count} files)")
        lines.append("File Distribution:")
        if not metas:
            lines.append("  (no files)")
        for meta in sorted(metas, key=lambda m: m["file_id"]):
            lines.append(f"  {meta['file_id']}: {', '.join(self.storage.locate(meta)) or 'none'}")
        return lines

    def config_info(self):
        return [
            f"Storage servers: {len(self.system_config['storage_servers'])}",
            f"Maximum clients: {self.system_config['max_clients']}",
            f"Cache capacity limit: {self.system_config['cache_size']} files",
            f"Operation timeout threshold: {self.system_config['operation_timeout']} seconds",
        ]

    def init_system(self):
        config_store.ensure_layout()
        return "System initialized."

    def cleanup_system(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                full = os.path.join(directory, name)
                if os.path.isdir(full) and not os.path.islink(full):
                    shutil.rmtree(full, ignore_errors=True)
                else:
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        self.sessions.clear_all()
        config_store.ensure_layout()
        return "System cleaned up."
