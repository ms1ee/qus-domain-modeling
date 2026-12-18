"""Proxy server: coordinates sessions, permissions, storage and logging."""

import os
import re
import shutil
import time

from distributed_fs.paths import SERVERS_DIR, CLIENTS_DIR, LOGS_DIR, current_client_id
from distributed_fs.config_store import ensure_default_config, load_system_config
from distributed_fs.auth import authenticate
from distributed_fs.errors import (
    FSError,
    FileNotFound,
    ValidationError,
    AuthError,
    SessionError,
    MaxClientsError,
)
from distributed_fs.locks import ResourceLock
from distributed_fs.oplog import log_operation
from distributed_fs.op_queue import enqueue_operation
from distributed_fs.permissions import (
    validate_level,
    set_permission,
    remove_permission,
    get_permission,
    enforce_access,
    is_allowed,
)
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster, MetadataStore, checksum_of, make_file_id

NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
FILE_BUSY_MESSAGE = "File is being written by another process. Please retry later."


def validate_file_name(name):
    if not name or not NAME_PATTERN.match(name) or name.strip(".") == "":
        raise ValidationError("Invalid file name. Use letters, digits, '.', '_' or '-'.")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        ensure_default_config()
        self.system_config = load_system_config()
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.storage.ensure_layout()
        self.metadata = MetadataStore()
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ----- helpers -----------------------------------------------------
    def _username(self, session_id):
        rec = self.sessions.get(session_id)
        if rec is None:
            raise SessionError("Not logged in. Please login first.")
        return rec["username"]

    def _locate(self, username, file_name):
        files = self.metadata.all()
        fid = make_file_id(username, file_name)
        if fid in files:
            return fid, dict(files[fid])
        matches = sorted(key for key, rec in files.items() if rec.get("file_name") == file_name)
        if not matches:
            raise FileNotFound("File not found.")
        return matches[0], dict(files[matches[0]])

    def _file_lock(self, fid):
        return ResourceLock(
            f"file_{fid}",
            wait_seconds=0,
            timeout_seconds=self.operation_timeout,
            busy_message=FILE_BUSY_MESSAGE,
        )

    # ----- system ------------------------------------------------------
    def init_system(self):
        ensure_default_config()
        self.storage.ensure_layout()

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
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
        ensure_default_config()
        self.storage.ensure_layout()

    # ----- session -----------------------------------------------------
    def login(self, username, password):
        if not authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise AuthError("Invalid username or password.")
        try:
            session_id = self.sessions.register(
                username, client_id=current_client_id(), pid=os.getpid()
            )
        except MaxClientsError:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "maximum clients reached")
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        username = self._username(session_id)
        self.sessions.unregister(session_id)
        log_operation(username, "LOGOUT", "-", "SUCCESS")
        return username

    # ----- file operations ---------------------------------------------
    def create_file(self, session_id, file_name, permission):
        username = self._username(session_id)
        validate_file_name(file_name)
        validate_level(permission)
        fid = make_file_id(username, file_name)
        enqueue_operation(current_client_id(), "CREATE_FILE", file_name, username)
        try:
            with self._file_lock(fid):
                if self.metadata.get(fid) is not None:
                    raise ValidationError("File already exists.")
                data = b""
                replicas = self.storage.write_replicas(username, fid, data)
                now = _now()
                self.metadata.put(fid, {
                    "file_id": fid,
                    "file_name": file_name,
                    "owner": username,
                    "created": now,
                    "updated": now,
                    "size": 0,
                    "checksum": checksum_of(data),
                    "replicas": replicas,
                })
                set_permission(fid, permission)
        except FSError as exc:
            log_operation(username, "CREATE_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(username, "CREATE_FILE", file_name, "SUCCESS", f"permission={permission}")

    def read_file(self, session_id, file_name):
        username = self._username(session_id)
        validate_file_name(file_name)
        enqueue_operation(current_client_id(), "READ_FILE", file_name, username)
        try:
            fid, rec = self._locate(username, file_name)
            enforce_access(username, rec["owner"], fid, "read")
            statuses, data = self.storage.collect(rec["owner"], fid, rec["checksum"])
            if data is None:
                raise FileNotFound("File data is unavailable on all storage servers.")
            if any(st in ("missing", "corrupted") for st in statuses.values()):
                repaired = self.storage.repair(rec["owner"], fid, data, statuses)
                if repaired:
                    log_operation(username, "RECOVERY", file_name, "SUCCESS",
                                  f"recovered_replicas={','.join(repaired)}")
            content = data.decode("utf-8", errors="replace")
        except FSError as exc:
            log_operation(username, "READ_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(username, "READ_FILE", file_name, "SUCCESS", f"owner={rec['owner']}")
        return content

    def write_file(self, session_id, file_name, content):
        username = self._username(session_id)
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise ValidationError("File exceeds the maximum size of 500KB.")
        enqueue_operation(current_client_id(), "WRITE_FILE", file_name, username)
        try:
            fid, rec = self._locate(username, file_name)
            enforce_access(username, rec["owner"], fid, "write")
            with self._file_lock(fid):
                replicas = self.storage.write_replicas(rec["owner"], fid, data)
                rec.update({
                    "size": len(data),
                    "checksum": checksum_of(data),
                    "updated": _now(),
                    "replicas": replicas,
                })
                self.metadata.put(fid, rec)
        except FSError as exc:
            log_operation(username, "WRITE_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(username, "WRITE_FILE", file_name, "SUCCESS",
                      f"owner={rec['owner']} size={len(data)}")

    def delete_file(self, session_id, file_name):
        username = self._username(session_id)
        validate_file_name(file_name)
        enqueue_operation(current_client_id(), "DELETE_FILE", file_name, username)
        try:
            fid, rec = self._locate(username, file_name)
            enforce_access(username, rec["owner"], fid, "delete")
            with self._file_lock(fid):
                self.storage.delete_replicas(rec["owner"], fid)
                self.metadata.remove(fid)
                remove_permission(fid)
        except FSError as exc:
            log_operation(username, "DELETE_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(username, "DELETE_FILE", file_name, "SUCCESS", f"owner={rec['owner']}")

    def search_files(self, session_id, keyword):
        username = self._username(session_id)
        if not keyword:
            raise ValidationError("A search keyword is required.")
        found = {}
        for server, owner, fid in self.storage.scan():
            entry = found.setdefault(fid, {"owner": owner, "locations": []})
            entry["locations"].append(server)
        kw = keyword.lower()
        results = []
        for fid in sorted(found):
            info = found[fid]
            prefix = info["owner"] + "_"
            name = fid[len(prefix):] if fid.startswith(prefix) else fid
            if kw not in name.lower():
                continue
            results.append({
                "file_name": name,
                "owner": info["owner"],
                "file_id": fid,
                "permission": get_permission(fid),
                "accessible": is_allowed(username, info["owner"], fid, "read"),
                "locations": sorted(info["locations"]),
            })
        log_operation(username, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        username = self._username(session_id)
        target_owner = owner or username
        rows = []
        for fid, rec in sorted(self.metadata.all().items()):
            if rec.get("owner") != target_owner:
                continue
            locations = self.storage.existing_locations(target_owner, fid)
            total = len(self.storage.server_names)
            if len(locations) == total:
                status = "healthy"
            elif locations:
                status = "degraded"
            else:
                status = "unavailable"
            rows.append({
                "file_name": rec.get("file_name"),
                "owner": target_owner,
                "size": rec.get("size", 0),
                "permission": get_permission(fid),
                "created": rec.get("created", "-"),
                "replicas": locations,
                "status": status,
            })
        log_operation(username, "LIST_FILES", target_owner, "SUCCESS", f"files={len(rows)}")
        return rows

    def integrity_check(self, session_id):
        username = self._username(session_id)
        results = []
        for fid, rec in sorted(self.metadata.all().items()):
            owner = rec["owner"]
            statuses, data = self.storage.collect(owner, fid, rec["checksum"])
            repaired = []
            if data is not None and any(st in ("missing", "corrupted") for st in statuses.values()):
                repaired = self.storage.repair(owner, fid, data, statuses)
                log_operation(username, "RECOVERY", rec["file_name"], "SUCCESS",
                              f"recovered_replicas={','.join(repaired)}")
            if data is None:
                overall = "lost"
            elif repaired:
                overall = "recovered"
            elif all(st == "ok" for st in statuses.values()):
                overall = "consistent"
            else:
                overall = "degraded"
            results.append({
                "file_id": fid,
                "file_name": rec["file_name"],
                "owner": owner,
                "replicas": statuses,
                "status": overall,
            })
        log_operation(username, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    def status(self):
        active = self.sessions.list_active()
        servers = {
            name: {"path": self.storage.server_dir(name), "health": self.storage.health(name)}
            for name in self.storage.server_names
        }
        distribution = {name: 0 for name in self.storage.server_names}
        for server, _owner, _fid in self.storage.scan():
            if server in distribution:
                distribution[server] += 1
        return {
            "active_clients": active,
            "max_clients": self.sessions.max_clients,
            "storage_servers": servers,
            "file_distribution": distribution,
            "total_files": len(self.metadata.all()),
        }
