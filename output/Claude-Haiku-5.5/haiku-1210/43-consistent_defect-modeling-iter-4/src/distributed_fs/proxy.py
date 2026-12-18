"""Proxy server: sessions, access control, locking, replication and search."""

import copy
import os
import re
from datetime import datetime

from distributed_fs import settings
from distributed_fs.auth import authenticate
from distributed_fs.concurrency import OperationQueue
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_event
from distributed_fs.permissions import is_allowed, normalize_permission
from distributed_fs.session import SessionStore
from distributed_fs.settings import read_json
from distributed_fs.storage import MetadataStore, ReplicaManager, checksum

FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
BUSY_MESSAGE = "File is being written by another process, please retry later."
NOT_LOGGED_IN = "Not logged in. Please login first."


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _validate_name(file_name):
    if not isinstance(file_name, str) or not FILE_NAME_PATTERN.match(file_name):
        raise FSError("Invalid file name.")


class Proxy:
    """Proxy server that mediates every request from clients."""

    def __init__(self):
        settings.ensure_layout()
        conf = copy.deepcopy(settings.DEFAULT_SYSTEM_CONFIG)
        raw = read_json(settings.SYSTEM_CONFIG_FILE, {})
        if isinstance(raw, dict):
            conf.update(raw)
        servers = [str(s) for s in conf["storage_servers"]]
        self.system_config = {
            "cache_size": int(conf["cache_capacity"]),
            "max_clients": int(conf["max_clients"]),
            "operation_timeout": int(conf["operation_timeout"]),
            "max_file_size": int(conf["max_file_size"]),
            "storage_servers": servers,
        }
        settings.ensure_layout(servers)
        self.sessions = SessionStore(self.system_config["max_clients"])
        self.metadata = MetadataStore()
        self.replicas = ReplicaManager(servers)
        self.queue = OperationQueue()

    # ----- helpers -------------------------------------------------------

    def _session(self, session_id):
        session = self.sessions.get(session_id)
        if not isinstance(session, dict) or session.get("login_status") != "online":
            raise FSError(NOT_LOGGED_IN)
        return session

    def _resolve(self, username, file_name):
        """Find the file id: the user's own file first, else another user's file."""
        files = self.metadata.all()
        own = "{}_{}".format(username, file_name)
        if own in files:
            return own
        for fid in sorted(files):
            record = files[fid] if isinstance(files[fid], dict) else {}
            owner = record.get("owner")
            if owner and fid == "{}_{}".format(owner, file_name):
                return fid
        return None

    def _lock_file(self, file_id):
        lock = FileLock("file_{}".format(file_id),
                        stale_after=self.system_config["operation_timeout"],
                        wait_timeout=0)
        if not lock.acquire():
            raise FSError(BUSY_MESSAGE)
        return lock

    @staticmethod
    def _file_name_part(file_id, owner):
        prefix = "{}_".format(owner)
        return file_id[len(prefix):] if file_id.startswith(prefix) else file_id

    # ----- session management --------------------------------------------

    def login(self, username, password):
        if not authenticate(username, password):
            log_event(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Login failed: invalid username or password.")
        client_id = "client_{}".format(os.getpid())
        session_id = self.sessions.create(username, client_id)
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", "session={}".format(session_id))
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_event(session["username"], "LOGOUT", "-", "SUCCESS")

    def get_username(self, session_id):
        return self._session(session_id)["username"]

    # ----- access control ------------------------------------------------

    def check_access(self, session_id, file_name, operation):
        """Verify permission for an operation; return the file id or raise FSError."""
        username = self.get_username(session_id)
        _validate_name(file_name)
        file_id = self._resolve(username, file_name)
        if file_id is None:
            raise FSError("File not found.")
        record = self.metadata.get(file_id)
        if not isinstance(record, dict):
            raise FSError("File not found.")
        owner = record.get("owner")
        level = record.get("permission", "private")
        allowed = is_allowed(username, owner, level, operation)
        log_event(username, "PERMISSION_CHECK", file_id,
                  "GRANTED" if allowed else "DENIED",
                  "permission={} operation={}".format(level, operation))
        if not allowed:
            raise FSError("Permission denied.")
        return file_id

    # ----- file operations -----------------------------------------------

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        username = session["username"]
        _validate_name(file_name)
        level = normalize_permission(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, or private.")
        file_id = "{}_{}".format(username, file_name)
        lock = self._lock_file(file_id)
        try:
            record = {
                "file_id": file_id,
                "owner": username,
                "permission": level,
                "created_at": _now(),
                "updated_at": _now(),
                "size": 0,
                "checksum": checksum(""),
            }
            if not self.metadata.try_put_new(file_id, record):
                raise FSError("File already exists.")
            try:
                self.replicas.write_all(username, file_id, "")
            except FSError:
                self.metadata.delete(file_id)
                raise
        except FSError as exc:
            log_event(username, "CREATE_FILE", file_id, "FAILED", str(exc))
            raise
        finally:
            lock.release()
        log_event(username, "CREATE_FILE", file_id, "SUCCESS", "permission={}".format(level))

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        username = session["username"]
        file_id = self.check_access(session_id, file_name, "write")
        record = self.metadata.get(file_id)
        if not isinstance(record, dict):
            raise FSError("File not found.")
        owner = record["owner"]
        size = len(content.encode("utf-8"))
        if size > self.system_config["max_file_size"]:
            raise FSError("File exceeds the 500KB size limit.")
        lock = self._lock_file(file_id)
        status = "FAILED"
        entry = None
        try:
            entry = self.queue.add(file_id, session.get("client_id"), "WRITE")
            self.replicas.write_all(owner, file_id, content)
            record = self.metadata.get(file_id) or record
            record.update(size=size, checksum=checksum(content),
                          updated_at=_now(), updated_by=username)
            self.metadata.put(file_id, record)
            status = "COMPLETED"
        except FSError as exc:
            log_event(username, "WRITE_FILE", file_id, "FAILED", str(exc))
            raise
        finally:
            if entry is not None:
                self.queue.finish(file_id, entry, status)
            lock.release()
        log_event(username, "WRITE_FILE", file_id, "SUCCESS", "size={}".format(size))

    def read_file(self, session_id, file_name):
        username = self.get_username(session_id)
        file_id = self.check_access(session_id, file_name, "read")
        record = self.metadata.get(file_id)
        if not isinstance(record, dict):
            raise FSError("File not found.")
        expected = record.get("checksum")
        content = self.replicas.read(record["owner"], file_id, expected)
        if expected and checksum(content) != expected:
            log_event(username, "INTEGRITY_WARNING", file_id, "MISMATCH")
        log_event(username, "READ_FILE", file_id, "SUCCESS", "size={}".format(len(content)))
        return content

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        username = session["username"]
        file_id = self.check_access(session_id, file_name, "delete")
        record = self.metadata.get(file_id)
        if not isinstance(record, dict):
            raise FSError("File not found.")
        owner = record["owner"]
        lock = self._lock_file(file_id)
        status = "FAILED"
        entry = None
        try:
            entry = self.queue.add(file_id, session.get("client_id"), "DELETE")
            self.replicas.delete_all(owner, file_id)
            self.metadata.delete(file_id)
            status = "COMPLETED"
        except FSError as exc:
            log_event(username, "DELETE_FILE", file_id, "FAILED", str(exc))
            raise
        finally:
            if entry is not None:
                self.queue.finish(file_id, entry, status)
            lock.release()
        log_event(username, "DELETE_FILE", file_id, "SUCCESS")

    def search_files(self, session_id, keyword):
        """Search storage server locations; return readable matches."""
        username = self.get_username(session_id)
        keyword_lower = keyword.lower()
        results = []
        files = self.metadata.all()
        for file_id in sorted(files):
            record = files[file_id] if isinstance(files[file_id], dict) else {}
            owner = record.get("owner")
            if not owner:
                continue
            name = self._file_name_part(file_id, owner)
            if keyword_lower not in name.lower():
                continue
            if not is_allowed(username, owner, record.get("permission", "private"), "read"):
                continue
            results.append({
                "file_id": file_id,
                "owner": owner,
                "locations": self.replicas.locations(owner, file_id),
            })
        log_event(username, "SEARCH_FILES", keyword, "SUCCESS", "matches={}".format(len(results)))
        return results

    def list_files(self, session_id, owner=None):
        """List files of the given user (default: current user) with replica status."""
        username = self.get_username(session_id)
        target = owner or username
        results = []
        files = self.metadata.all()
        for file_id in sorted(files):
            record = files[file_id] if isinstance(files[file_id], dict) else {}
            if record.get("owner") != target:
                continue
            level = record.get("permission", "private")
            if target != username and not is_allowed(username, target, level, "read"):
                continue
            results.append({
                "file_id": file_id,
                "owner": target,
                "permission": level,
                "size": record.get("size", 0),
                "replicas": self.replicas.replica_states(target, file_id),
            })
        log_event(username, "LIST_FILES", target, "SUCCESS", "count={}".format(len(results)))
        return results

    # ----- integrity, status, configuration ------------------------------

    def integrity_check(self):
        report = []
        files = self.metadata.all()
        for file_id in sorted(files):
            record = files[file_id] if isinstance(files[file_id], dict) else {}
            owner = record.get("owner")
            expected = record.get("checksum")
            contents = {s: self.replicas.read_raw(s, owner, file_id)
                        for s in self.system_config["storage_servers"]}
            existence = {s: ("OK" if c is not None else "MISSING") for s, c in contents.items()}
            present = [c for c in contents.values() if c is not None]
            if not present:
                replica_state = "LOST"
                integrity = "LOST"
            else:
                if any(c is None for c in contents.values()):
                    replica_state = "DEGRADED"
                elif len(set(present)) > 1:
                    replica_state = "INCONSISTENT"
                else:
                    replica_state = "CONSISTENT"
                if all(checksum(c) == expected for c in present):
                    integrity = "OK"
                else:
                    integrity = "CORRUPTED"
            report.append({
                "file_id": file_id,
                "existence": existence,
                "replica_state": replica_state,
                "integrity": integrity,
            })
        log_event("system", "INTEGRITY_CHECK", "-", "COMPLETED", "files={}".format(len(report)))
        return report

    def system_status(self):
        distribution = {}
        for file_id, record in sorted(self.metadata.all().items()):
            if isinstance(record, dict) and record.get("owner"):
                distribution[file_id] = self.replicas.locations(record["owner"], file_id)
        return {
            "active_sessions": self.sessions.active_count(),
            "max_clients": self.system_config["max_clients"],
            "servers": self.replicas.server_status(),
            "distribution": distribution,
        }

    def config_summary(self):
        return dict(self.system_config)

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/) but keep config/."""
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
            settings.remove_tree_contents(directory)
        settings.ensure_layout(self.system_config["storage_servers"])
        log_event("system", "CLEANUP", "-", "SUCCESS")
