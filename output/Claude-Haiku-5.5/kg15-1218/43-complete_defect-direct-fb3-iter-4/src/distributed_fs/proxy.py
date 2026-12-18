"""Proxy server: authentication, sessions, permissions, replication and recovery.

Clients talk to the Proxy, which coordinates the storage servers. Every file
is kept as two replicas (one per storage server). Writes are synchronous to
all available replicas; reads verify checksums and repair damaged replicas
from an intact copy.
"""
import hashlib
import os
import re
import time

from distributed_fs.access import PERMISSION_LEVELS, AccessControl
from distributed_fs.config import ensure_layout, load_system_config, load_users
from distributed_fs.errors import FSError, PermissionDenied
from distributed_fs.lockfile import locked
from distributed_fs.logger import log_operation
from distributed_fs.metadata import MetadataStore
from distributed_fs.operation_queue import queued_operation
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageCluster

FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")
WRITE_BUSY_MESSAGE = "File is being written by another process, please retry later."


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.metadata = MetadataStore(self.timeout)
        self.access = AccessControl(self.timeout)
        self.sessions = SessionStore(self.system_config["max_clients"], self.timeout)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not FILE_NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use 1-64 letters, digits, '_', '.' or '-'.")

    def _session(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            raise FSError("Not logged in. Please login first.")
        return record

    def _resolve(self, username, file_name):
        """Own file first; otherwise another user's file of that name."""
        matches = [
            (fid, rec) for fid, rec in self.metadata.all().items()
            if rec.get("name") == file_name
        ]
        for fid, rec in matches:
            if rec.get("owner") == username:
                return fid, rec
        if not matches:
            raise FSError("File not found.")
        matches.sort(key=lambda item: item[1].get("owner", ""))
        return matches[0]

    def _check_permission(self, session, file_id, owner, action):
        level = self.access.level_of(file_id)
        allowed = AccessControl.is_allowed(level, owner, session["username"], action)
        log_operation(
            session["username"], session["client_id"], "PERMISSION_CHECK", file_id,
            "GRANTED" if allowed else "DENIED",
            permission=level or "none", action=action,
            verification="PASS" if allowed else "FAIL",
        )
        if not allowed:
            raise PermissionDenied()

    def _write_replicas(self, owner, file_id, data):
        """Write to every available server. Returns the list of servers written."""
        return [
            server for server in self.storage.server_names
            if self.storage.write_replica(server, owner, file_id, data)
        ]

    def _inspect(self, owner, file_id, expected_sha):
        """Return (states, copies): replica state per server and intact copies."""
        states, copies = {}, {}
        for server in self.storage.server_names:
            if not self.storage.is_available(server):
                states[server] = "OFFLINE"
                continue
            data = self.storage.read_replica(server, owner, file_id)
            if data is None:
                states[server] = "MISSING"
            elif sha256_hex(data) != expected_sha:
                states[server] = "CORRUPT"
            else:
                states[server] = "OK"
                copies[server] = data
        return states, copies

    def _repair(self, file_id, owner, expected_sha, good, servers):
        """Rewrite damaged replicas from an intact copy. Returns repaired servers."""
        repaired = []
        if not servers:
            return repaired
        current = self.metadata.get(file_id)
        if current is None or current.get("sha256") != expected_sha:
            return repaired  # metadata changed concurrently; do not overwrite
        for server in servers:
            if self.storage.write_replica(server, owner, file_id, good):
                repaired.append(server)
        return repaired

    def _read_verified(self, session, file_id, meta):
        data = None
        states = {}
        for attempt in range(5):
            current = self.metadata.get(file_id) or meta
            states, copies = self._inspect(current["owner"], file_id, current.get("sha256"))
            if copies:
                data = next(iter(copies.values()))
                meta = current
                break
            time.sleep(0.1)  # a write may be in progress; retry briefly
        if data is None:
            raise FSError("File data is unavailable: no intact replica exists.")
        damaged = [s for s, st in states.items() if st in ("MISSING", "CORRUPT")]
        repaired = self._repair(file_id, meta["owner"], meta.get("sha256"), data, damaged)
        if repaired:
            log_operation(session["username"], session["client_id"], "RECOVERY", file_id,
                          "SUCCESS", servers=",".join(repaired))
        return data

    # --------------------------------------------------------- session methods

    def login(self, username, password):
        """Authenticate and open a session. Returns (session_id, client_id)."""
        users = load_users()
        if username not in users:
            log_operation(username, None, "LOGIN_FAILED", username, "FAILED", reason="unknown user")
            raise FSError("Login failed: user does not exist.")
        if users[username] != password:
            log_operation(username, None, "LOGIN_FAILED", username, "FAILED", reason="wrong password")
            raise FSError("Login failed: incorrect password.")
        session_id, client_id = self.sessions.register(username, os.getpid())
        log_operation(username, client_id, "LOGIN_SUCCESS")
        return session_id, client_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.end(session_id)
        log_operation(session["username"], session["client_id"], "LOGOUT")

    # ----------------------------------------------------------- file methods

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username, client_id = session["username"], session["client_id"]
        self._validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = f"{username}_{file_name}"
        with queued_operation(client_id, username, "CREATE_FILE", file_id):
            with locked(f"file_{file_id}", self.timeout, 0.0, WRITE_BUSY_MESSAGE):
                if self.metadata.get(file_id) is not None:
                    raise FSError("File already exists.")
                data = b""
                if not self._write_replicas(username, file_id, data):
                    raise FSError("No storage server is available.")
                now = _now()
                self.metadata.put(file_id, {
                    "file_id": file_id,
                    "owner": username,
                    "name": file_name,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "sha256": sha256_hex(data),
                })
                self.access.set_level(file_id, permission)
            log_operation(username, client_id, "CREATE_FILE", file_id, "SUCCESS",
                          permission=permission)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        self._validate_name(file_name)
        file_id, meta = self._resolve(session["username"], file_name)
        with queued_operation(session["client_id"], session["username"], "READ_FILE", file_id):
            self._check_permission(session, file_id, meta["owner"], "read")
            data = self._read_verified(session, file_id, meta)
            log_operation(session["username"], session["client_id"], "READ_FILE", file_id, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username, client_id = session["username"], session["client_id"]
        self._validate_name(file_name)
        if not isinstance(content, str):
            content = str(content)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError(f"File exceeds the size limit of {self.max_file_size // 1024}KB.")
        file_id, meta = self._resolve(username, file_name)
        owner = meta["owner"]
        with queued_operation(client_id, username, "WRITE_FILE", file_id):
            self._check_permission(session, file_id, owner, "write")
            with locked(f"file_{file_id}", self.timeout, 0.0, WRITE_BUSY_MESSAGE):
                if not self._write_replicas(owner, file_id, data):
                    raise FSError("No storage server is available.")
                self.metadata.update(file_id, size=len(data), sha256=sha256_hex(data), modified=_now())
            log_operation(username, client_id, "WRITE_FILE", file_id, "SUCCESS", size=len(data))

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username, client_id = session["username"], session["client_id"]
        self._validate_name(file_name)
        file_id, meta = self._resolve(username, file_name)
        owner = meta["owner"]
        with queued_operation(client_id, username, "DELETE_FILE", file_id):
            self._check_permission(session, file_id, owner, "delete")
            with locked(f"file_{file_id}", self.timeout, 0.0, WRITE_BUSY_MESSAGE):
                for server in self.storage.server_names:
                    self.storage.remove_replica(server, owner, file_id)
                self.metadata.delete(file_id)
                self.access.remove(file_id)
            log_operation(username, client_id, "DELETE_FILE", file_id, "SUCCESS")

    def search_files(self, session_id, keyword):
        """Search file names across metadata and all storage server locations."""
        session = self._session(session_id)
        if not keyword:
            raise FSError("Usage: search <keyword>")
        needle = keyword.lower()
        entries = {}
        for file_id, meta in self.metadata.all().items():
            entries[file_id] = {"file_id": file_id, "owner": meta["owner"],
                                "name": meta["name"], "locations": []}
        for server, owner, file_id in self.storage.scan():
            entry = entries.get(file_id)
            if entry is None:
                prefix = owner + "_"
                name = file_id[len(prefix):] if file_id.startswith(prefix) else file_id
                entry = entries[file_id] = {"file_id": file_id, "owner": owner,
                                            "name": name, "locations": []}
            entry["locations"].append(server)
        results = []
        for file_id in sorted(entries):
            entry = entries[file_id]
            if needle not in entry["name"].lower():
                continue
            level = self.access.level_of(file_id)
            if not AccessControl.is_allowed(level, entry["owner"], session["username"], "read"):
                continue
            entry["permission"] = level or "-"
            results.append(entry)
        log_operation(session["username"], session["client_id"], "SEARCH", keyword, "SUCCESS",
                      matches=len(results))
        return results

    def list_files(self, session_id, owner=None):
        """List a user's files (default: current user) with replica distribution."""
        session = self._session(session_id)
        owner = owner or session["username"]
        items = []
        for file_id, meta in sorted(self.metadata.all().items()):
            if meta.get("owner") != owner:
                continue
            replicas = {}
            for server in self.storage.server_names:
                if not self.storage.is_available(server):
                    replicas[server] = "OFFLINE"
                elif self.storage.replica_present(server, owner, file_id):
                    replicas[server] = "PRESENT"
                else:
                    replicas[server] = "MISSING"
            items.append({
                "file_id": file_id,
                "name": meta["name"],
                "owner": owner,
                "permission": self.access.level_of(file_id) or "-",
                "size": meta.get("size", 0),
                "replicas": replicas,
            })
        log_operation(session["username"], session["client_id"], "LIST_FILES", owner, "SUCCESS",
                      files=len(items))
        return items

    def integrity_check(self, session_id):
        """Verify existence and content of every replica; repair when possible."""
        session = self._session(session_id)
        reports = []
        for file_id, meta in sorted(self.metadata.all().items()):
            owner = meta["owner"]
            expected = meta.get("sha256")
            states, copies = self._inspect(owner, file_id, expected)
            if not copies:
                overall = "LOST"
            else:
                good = next(iter(copies.values()))
                damaged = [s for s, st in states.items() if st in ("MISSING", "CORRUPT")]
                for server in self._repair(file_id, owner, expected, good, damaged):
                    states[server] = "RECOVERED"
                if any(st == "OFFLINE" for st in states.values()):
                    overall = "DEGRADED"
                elif any(st in ("MISSING", "CORRUPT") for st in states.values()):
                    overall = "DEGRADED"
                elif "RECOVERED" in states.values():
                    overall = "RECOVERED"
                else:
                    overall = "CONSISTENT"
            reports.append({
                "file_id": file_id,
                "owner": owner,
                "name": meta["name"],
                "replicas": states,
                "state": overall,
            })
        log_operation(session["username"], session["client_id"], "INTEGRITY_CHECK", "-", "SUCCESS",
                      files=len(reports))
        return reports

    def status(self):
        """System status: active clients, storage servers and file distribution."""
        active = [
            {"client_id": rec["client_id"], "username": rec["username"], "pid": rec.get("pid")}
            for _, rec in self.sessions.online()
        ]
        active.sort(key=lambda item: item["client_id"])
        distribution = {}
        for file_id, meta in sorted(self.metadata.all().items()):
            distribution[file_id] = [
                server for server in self.storage.server_names
                if self.storage.replica_present(server, meta["owner"], file_id)
            ]
        return {
            "active_clients": active,
            "max_clients": self.sessions.max_clients,
            "storage_servers": self.storage.health(),
            "file_distribution": distribution,
        }
