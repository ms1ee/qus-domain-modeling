"""Proxy server: mediates every client request to the storage servers."""

import os
import shutil
import time
import uuid

from distributed_fs.config import ensure_layout, load_system_config, load_users
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.locking import resource_lock, state_lock
from distributed_fs.logger import log_operation
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, METADATA_FILE, SERVERS_DIR, TEMP_DIR
from distributed_fs.permissions import (
    VALID_PERMISSIONS,
    allowed,
    load_permissions,
    save_permissions,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster, checksum

BUSY_MESSAGE = "File is being written by another process, please retry later."


def _validate_name(name):
    if (not name or name in (".", "..") or len(name) > 128
            or any(ch in name for ch in '/\\:*?"<>|')
            or any(ord(ch) < 32 for ch in name)):
        raise FSError("Invalid file name.")


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config.get("operation_timeout", 30))
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.max_file_size = int(self.system_config.get("max_file_size", 512000))
        self.storage = StorageCluster(
            self.system_config["storage_servers"],
            self.system_config.get("replication_factor", 2),
        )
        self.sessions = SessionManager(self.max_clients, self.timeout)

    # ------------------------------------------------------------------ helpers
    def _load_meta(self):
        meta = read_json(METADATA_FILE, {"files": {}})
        if not isinstance(meta, dict) or not isinstance(meta.get("files"), dict):
            meta = {"files": {}}
        return meta

    def _save_meta(self, meta):
        write_json(METADATA_FILE, meta)

    @staticmethod
    def _file_resource(file_id):
        return f"file_{file_id}"

    @staticmethod
    def _resolve(meta, username, file_name):
        """Own file of that name first, otherwise another user's file."""
        files = meta["files"]
        own = f"{username}_{file_name}"
        if own in files and files[own].get("owner") == username:
            return own
        matches = sorted(fid for fid, info in files.items() if info.get("name") == file_name)
        return matches[0] if matches else None

    def _locate(self, username, file_name):
        meta = self._load_meta()
        file_id = self._resolve(meta, username, file_name)
        if file_id is None:
            raise FSError("File not found.")
        return file_id, meta["files"][file_id]

    def _authorize(self, username, file_id, owner, operation):
        level = load_permissions().get(file_id, "private")
        ok = allowed(level, operation, username == owner)
        log_operation(username, "PERMISSION_CHECK", file_id,
                      "GRANTED" if ok else "DENIED",
                      operation=operation, permission=level,
                      verification="PASS" if ok else "FAIL")
        if not ok:
            raise FSError("Permission denied.")

    @staticmethod
    def _finish_queue(path, entry, code, message):
        entry["status"] = "DONE" if code == 0 else "FAILED"
        entry["response"] = {"status_code": code, "message": message, "data": None}
        try:
            write_json(path, entry)
        except OSError:
            pass

    def _run(self, session, operation, target, func):
        """Record the request in the operation queue, execute, log and respond."""
        username = session["username"]
        timestamp = time.time()
        entry = {
            "client_id": session["client_id"],
            "username": username,
            "request_timestamp": timestamp,
            "operation": operation,
            "target": target,
            "status": "PENDING",
            "response": None,
        }
        queue_path = os.path.join(
            TEMP_DIR,
            f"queue_{int(timestamp * 1000)}_client{session['client_id']}_"
            f"{operation}_{uuid.uuid4().hex[:8]}.json",
        )
        write_json(queue_path, entry)
        try:
            result = func()
        except FSError as exc:
            self._finish_queue(queue_path, entry, 1, str(exc))
            log_operation(username, operation, target, "FAILURE", reason=str(exc))
            raise
        self._finish_queue(queue_path, entry, 0, "OK")
        log_operation(username, operation, target, "SUCCESS")
        return result

    # ----------------------------------------------------------------- sessions
    def get_session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in or session expired. Please login first.")
        return session

    def login(self, username, password):
        """Authenticate and open a session. Returns (session_id, client_id)."""
        users = load_users()
        record = users.get(username) if isinstance(users, dict) else None
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", reason="bad credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id, client_id = self.sessions.login(username)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", reason=str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", client_id=client_id)
        return session_id, client_id

    def logout(self, session_id):
        session = self.get_session(session_id)
        self.sessions.logout(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS",
                      client_id=session["client_id"])

    def list_active_clients(self):
        return self.sessions.list_active()

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission="private"):
        session = self.get_session(session_id)
        user = session["username"]

        def op():
            _validate_name(file_name)
            if permission not in VALID_PERMISSIONS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            file_id = f"{user}_{file_name}"
            with resource_lock(self._file_resource(file_id), self.timeout, BUSY_MESSAGE):
                with state_lock("metadata", self.timeout):
                    meta = self._load_meta()
                    if file_id in meta["files"]:
                        raise FSError("File already exists.")
                    self.storage.write_replicas(user, file_id, "")
                    now = time.time()
                    meta["files"][file_id] = {
                        "owner": user,
                        "name": file_name,
                        "size": 0,
                        "created": now,
                        "modified": now,
                        "sha256": checksum(""),
                    }
                    self._save_meta(meta)
                    perms = load_permissions()
                    perms[file_id] = permission
                    save_permissions(perms)
            return file_id

        return self._run(session, "CREATE_FILE", file_name, op)

    def read_file(self, session_id, file_name):
        session = self.get_session(session_id)
        user = session["username"]

        def op():
            _validate_name(file_name)
            file_id, info = self._locate(user, file_name)
            self._authorize(user, file_id, info["owner"], "read")
            content, repaired = self.storage.read_verified(
                info["owner"], file_id, info.get("sha256"))
            if repaired:
                log_operation(user, "RECOVER_REPLICA", file_id, "SUCCESS",
                              servers=",".join(repaired))
            return content

        return self._run(session, "READ_FILE", file_name, op)

    def write_file(self, session_id, file_name, content):
        session = self.get_session(session_id)
        user = session["username"]

        def op():
            _validate_name(file_name)
            size = len(content.encode("utf-8"))
            if size > self.max_file_size:
                raise FSError("File exceeds the size limit of 500KB.")
            file_id, info = self._locate(user, file_name)
            self._authorize(user, file_id, info["owner"], "write")
            with resource_lock(self._file_resource(file_id), self.timeout, BUSY_MESSAGE):
                self.storage.write_replicas(info["owner"], file_id, content)
                with state_lock("metadata", self.timeout):
                    meta = self._load_meta()
                    current = meta["files"].get(file_id)
                    if current is None:
                        raise FSError("File not found.")
                    current.update(size=size, modified=time.time(),
                                   sha256=checksum(content))
                    self._save_meta(meta)
            return file_id

        return self._run(session, "WRITE_FILE", file_name, op)

    def delete_file(self, session_id, file_name):
        session = self.get_session(session_id)
        user = session["username"]

        def op():
            _validate_name(file_name)
            file_id, info = self._locate(user, file_name)
            self._authorize(user, file_id, info["owner"], "delete")
            owner = info["owner"]
            with resource_lock(self._file_resource(file_id), self.timeout, BUSY_MESSAGE):
                with state_lock("metadata", self.timeout):
                    meta = self._load_meta()
                    if file_id not in meta["files"]:
                        raise FSError("File not found.")
                    del meta["files"][file_id]
                    self._save_meta(meta)
                    perms = load_permissions()
                    perms.pop(file_id, None)
                    save_permissions(perms)
                self.storage.delete_replicas(owner, file_id)
            return file_id

        return self._run(session, "DELETE_FILE", file_name, op)

    def search_files(self, session_id, keyword):
        session = self.get_session(session_id)
        user = session["username"]

        def op():
            meta = self._load_meta()
            perms = load_permissions()
            scanned = self.storage.scan_files()
            needle = keyword.lower()
            results = []
            for file_id in sorted(set(scanned) | set(meta["files"])):
                info = meta["files"].get(file_id)
                if info is not None:
                    owner, name = info["owner"], info["name"]
                elif file_id in scanned:
                    owner = scanned[file_id]["owner"]
                    prefix = owner + "_"
                    name = file_id[len(prefix):] if file_id.startswith(prefix) else file_id
                else:
                    continue
                if needle not in name.lower():
                    continue
                level = perms.get(file_id, "private")
                if not allowed(level, "read", user == owner):
                    continue
                results.append({
                    "file": name,
                    "file_id": file_id,
                    "owner": owner,
                    "permission": level,
                    "replicas": sorted(scanned.get(file_id, {}).get("servers", [])),
                })
            return results

        return self._run(session, "SEARCH_FILES", keyword, op)

    def list_files(self, session_id, owner=None):
        session = self.get_session(session_id)
        user = session["username"]
        target_owner = owner or user

        def op():
            meta = self._load_meta()
            perms = load_permissions()
            rows = []
            for file_id in sorted(meta["files"]):
                info = meta["files"][file_id]
                if info["owner"] != target_owner:
                    continue
                level = perms.get(file_id, "private")
                if not allowed(level, "read", user == info["owner"]):
                    continue
                locations = self.storage.locations(info["owner"], file_id)
                rows.append({
                    "file": info["name"],
                    "file_id": file_id,
                    "owner": info["owner"],
                    "permission": level,
                    "size": info.get("size", 0),
                    "modified": info.get("modified", 0),
                    "replicas": locations,
                    "distribution": ("complete"
                                     if len(locations) >= self.storage.replication_factor
                                     else "degraded"),
                })
            return rows

        return self._run(session, "LIST_FILES", target_owner, op)

    # ------------------------------------------------------- system operations
    def integrity_check(self):
        """Verify existence and content of every replica; repair when possible."""
        meta = self._load_meta()
        results = []
        for file_id in sorted(meta["files"]):
            info = meta["files"][file_id]
            owner = info["owner"]
            expected = info.get("sha256")
            states = {}
            good = None
            for server in self.storage.server_names:
                if not self.storage.is_healthy(server):
                    states[server] = "UNAVAILABLE"
                    continue
                text = self.storage.read_copy(server, owner, file_id)
                if text is None:
                    states[server] = "MISSING"
                elif checksum(text) == expected:
                    states[server] = "OK"
                    if good is None:
                        good = text
                else:
                    states[server] = "CORRUPTED"
            if good is None:
                status = "LOST"
            else:
                recovered = False
                for server, state in list(states.items()):
                    if state in ("MISSING", "CORRUPTED"):
                        try:
                            self.storage.write_copy(server, owner, file_id, good)
                            states[server] = "RECOVERED"
                            recovered = True
                        except OSError:
                            pass
                if any(s == "UNAVAILABLE" for s in states.values()):
                    status = "DEGRADED"
                elif recovered:
                    status = "RECOVERED"
                else:
                    status = "CONSISTENT"
            results.append({
                "file_id": file_id,
                "owner": owner,
                "status": status,
                "replicas": states,
            })
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", files=len(results))
        return results

    def system_status(self):
        meta = self._load_meta()
        scanned = self.storage.scan_files()
        health = self.storage.health_report()
        servers = []
        for name in self.storage.server_names:
            count = sum(1 for entry in scanned.values() if name in entry["servers"])
            servers.append({
                "name": name,
                "status": "ONLINE" if health.get(name) else "OFFLINE",
                "files": count,
            })
        distribution = {fid: sorted(entry["servers"]) for fid, entry in sorted(scanned.items())}
        return {
            "active_clients": self.sessions.list_active(),
            "storage_servers": servers,
            "total_files": len(meta["files"]),
            "file_distribution": distribution,
        }

    def cleanup(self):
        """Delete user data in servers/, clients/ and logs/; keep config/."""
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_layout()
        log_operation("system", "CLEANUP", "-", "SUCCESS")
