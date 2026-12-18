"""Proxy server: the single gateway between clients and storage servers.

Responsibilities: session/login management, permission checks, per-file
write locking, operation queue records, replication, recovery and audit logs.
Methods raise FSError with a user-facing message on failure.
"""

import os
import re
import shutil
import time

from distributed_fs.config import (
    BASE_DIR,
    CLIENTS_DIR,
    CONFIG_DIR,
    FILE_META_FILE,
    LOGS_DIR,
    MAX_FILE_BYTES,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    TEMP_DIR,
    ensure_directories,
    load_system_config,
    load_users,
)
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.locking import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.opqueue import OperationQueue
from distributed_fs.permissions import is_allowed, verify
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster, checksum

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
BUSY_MESSAGE = "File is being written by another process, please retry later."
META_LOCK_NAME = "metadata"


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _dir_size(path):
    total = 0
    for root, _dirs, files in os.walk(str(path)):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


class Proxy:
    def __init__(self):
        ensure_directories()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        session = self.sessions.get_session(session_id)
        if session is None:
            raise FSError("Not logged in. Please use: login <username> <password>")
        return session

    def _meta_lock(self):
        lock = FileLock(META_LOCK_NAME, self.timeout)
        if not lock.acquire(wait=10.0):
            raise FSError("System busy, please retry later.")
        return lock

    @staticmethod
    def _index():
        meta = read_json(FILE_META_FILE, {})
        perms = read_json(PERMISSIONS_FILE, {})
        if not isinstance(meta, dict):
            meta = {}
        if not isinstance(perms, dict):
            perms = {}
        return meta, perms

    @staticmethod
    def _save_index(meta, perms):
        write_json(FILE_META_FILE, meta)
        write_json(PERMISSIONS_FILE, perms)

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")

    def _resolve(self, user, file_name):
        """Return (file_id, metadata, permission). Prefers the user's own file."""
        meta, perms = self._index()
        own = f"{user}_{file_name}"
        if own in meta:
            file_id = own
        else:
            matches = sorted(fid for fid, m in meta.items() if m.get("name") == file_name)
            if not matches:
                raise FSError("File not found.")
            file_id = matches[0]
        level = perms.get(file_id, "private")
        return file_id, meta[file_id], level

    @staticmethod
    def _check(user, file_id, meta, level, operation):
        if not verify(user, meta.get("owner"), level, operation, file_id):
            raise FSError("Permission denied.")

    # ---------------------------------------------------------------- sessions
    def login(self, username, password, pid=None):
        users = load_users()
        record = users.get(username)
        if not isinstance(record, dict) or record.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id, client_id = self.sessions.open_session(
                username, pid if pid is not None else os.getpid())
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client{client_id}")
        return {"session_id": session_id, "client_id": client_id, "username": username}

    def logout(self, session_id):
        record = self.sessions.close_session(session_id)
        if record is None:
            raise FSError("Not logged in.")
        log_operation(record.get("username"), "LOGOUT", "-", "SUCCESS", f"client{record.get('client_id')}")
        return record

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        file_id = f"{user}_{file_name}"
        try:
            self._validate_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            verify(user, user, permission, "create", file_id)
            lock = self._meta_lock()
            try:
                meta, perms = self._index()
                if file_id in meta:
                    raise FSError("File already exists.")
                qpath = OperationQueue.enqueue(client_id, user, "create", file_id,
                                               {"permission": permission})
                try:
                    replicas = self.storage.write_replicas(user, file_id, "")
                    meta[file_id] = {
                        "name": file_name,
                        "owner": user,
                        "created": _now(),
                        "modified": _now(),
                        "size": 0,
                        "checksum": checksum(""),
                        "replicas": replicas,
                    }
                    perms[file_id] = permission
                    self._save_index(meta, perms)
                except Exception:
                    OperationQueue.finish(qpath, "failed")
                    raise
                OperationQueue.finish(qpath, "completed")
            finally:
                lock.release()
        except FSError as exc:
            log_operation(user, "CREATE_FILE", file_id, "FAILED", str(exc))
            raise
        log_operation(user, "CREATE_FILE", file_id, "SUCCESS",
                      f"client{client_id} permission={permission}")
        return dict(meta[file_id], file_id=file_id, permission=permission)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        try:
            file_id, meta, level = self._resolve(user, file_name)
            self._check(user, file_id, meta, level, "read")
            content, repaired = self.storage.read_file(meta["owner"], file_id, meta["checksum"])
        except FSError as exc:
            log_operation(user, "READ_FILE", file_name, "FAILED", str(exc))
            raise
        if repaired:
            log_operation("system", "REPLICA_RECOVERY", file_id, "RECOVERED",
                          f"servers={','.join(repaired)}")
        log_operation(user, "READ_FILE", file_id, "SUCCESS",
                      f"client{session['client_id']} permission={level}")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        try:
            file_id, meta, level = self._resolve(user, file_name)
            self._check(user, file_id, meta, level, "write")
            if not isinstance(content, str):
                raise FSError("Content must be text.")
            size = len(content.encode("utf-8"))
            if size > MAX_FILE_BYTES:
                raise FSError("File exceeds the 500KB size limit.")

            lock = FileLock(f"file_{file_id}", self.timeout)
            if not lock.acquire(wait=0.0):
                raise FSError(BUSY_MESSAGE)
            try:
                qpath = OperationQueue.enqueue(client_id, user, "write", file_id, {"size": size})
                try:
                    replicas = self.storage.write_replicas(meta["owner"], file_id, content)
                    digest = checksum(content)
                    mlock = self._meta_lock()
                    try:
                        index, perms = self._index()
                        if file_id not in index:
                            raise FSError("File not found.")
                        index[file_id].update({
                            "size": size,
                            "checksum": digest,
                            "replicas": replicas,
                            "modified": _now(),
                        })
                        self._save_index(index, perms)
                    finally:
                        mlock.release()
                except Exception:
                    OperationQueue.finish(qpath, "failed")
                    raise
                OperationQueue.finish(qpath, "completed")
            finally:
                lock.release()
        except FSError as exc:
            log_operation(user, "WRITE_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(user, "WRITE_FILE", file_id, "SUCCESS",
                      f"client{client_id} size={size} replicas={','.join(replicas)}")
        return dict(index[file_id], file_id=file_id)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        client_id = session["client_id"]
        try:
            file_id, meta, level = self._resolve(user, file_name)
            self._check(user, file_id, meta, level, "delete")
            lock = FileLock(f"file_{file_id}", self.timeout)
            if not lock.acquire(wait=0.0):
                raise FSError(BUSY_MESSAGE)
            try:
                qpath = OperationQueue.enqueue(client_id, user, "delete", file_id)
                try:
                    mlock = self._meta_lock()
                    try:
                        index, perms = self._index()
                        index.pop(file_id, None)
                        perms.pop(file_id, None)
                        self._save_index(index, perms)
                    finally:
                        mlock.release()
                    self.storage.delete_replicas(meta["owner"], file_id)
                except Exception:
                    OperationQueue.finish(qpath, "failed")
                    raise
                OperationQueue.finish(qpath, "completed")
            finally:
                lock.release()
        except FSError as exc:
            log_operation(user, "DELETE_FILE", file_name, "FAILED", str(exc))
            raise
        log_operation(user, "DELETE_FILE", file_id, "SUCCESS", f"client{client_id}")
        return file_id

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        if not keyword:
            raise FSError("Usage: search <keyword>")
        needle = keyword.lower()
        meta, perms = self._index()
        results = []
        for file_id, record in sorted(meta.items()):
            name = record.get("name", "")
            owner = record.get("owner", "")
            level = perms.get(file_id, "private")
            if needle not in name.lower():
                continue
            if not is_allowed(level, owner == user, "read"):
                continue
            results.append({
                "file_id": file_id,
                "name": name,
                "owner": owner,
                "permission": level,
                "locations": self.storage.locate(owner, file_id),
            })
        log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        meta, perms = self._index()
        results = []
        for file_id, record in sorted(meta.items()):
            if record.get("owner") != target:
                continue
            level = perms.get(file_id, "private")
            if not is_allowed(level, target == user, "read"):
                continue
            results.append({
                "file_id": file_id,
                "name": record.get("name"),
                "owner": target,
                "permission": level,
                "size": record.get("size", 0),
                "locations": self.storage.locate(target, file_id),
                "replicas": record.get("replicas", []),
            })
        return results

    # ------------------------------------------------------ system functions
    def integrity(self):
        meta, _perms = self._index()
        report = []
        for file_id, record in sorted(meta.items()):
            owner = record.get("owner")
            statuses, good = self.storage.check_replicas(owner, file_id, record.get("checksum"))
            repaired = self.storage.repair_replicas(owner, file_id, good, statuses) if good else []
            for server_id in repaired:
                statuses[server_id] = "repaired"
            if repaired:
                log_operation("system", "REPLICA_RECOVERY", file_id, "RECOVERED",
                              f"servers={','.join(repaired)}")
            consistent = good is not None and all(
                st in ("ok", "repaired") for st in statuses.values())
            report.append({
                "file_id": file_id,
                "name": record.get("name"),
                "owner": owner,
                "exists": good is not None,
                "replicas": statuses,
                "repaired": repaired,
                "consistent": consistent,
            })
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}")
        return report

    def status(self):
        meta, perms = self._index()
        files = {}
        for file_id, record in sorted(meta.items()):
            owner = record.get("owner")
            files[file_id] = {
                "name": record.get("name"),
                "owner": owner,
                "permission": perms.get(file_id, "private"),
                "size": record.get("size", 0),
                "locations": self.storage.locate(owner, file_id),
                "replicas": record.get("replicas", []),
            }
        disk = sum(_dir_size(p) for p in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR, TEMP_DIR, CONFIG_DIR))
        return {
            "active_clients": self.sessions.list_active(),
            "servers": self.storage.health_report(),
            "files": files,
            "disk_usage": disk,
        }

    def config(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_directories()
        self.storage = StorageCluster(self.system_config["storage_servers"])
        log_operation("system", "INIT", "-", "SUCCESS")

    def cleanup_system(self):
        lock = self._meta_lock()
        try:
            for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
                if not directory.exists():
                    continue
                for child in directory.iterdir():
                    try:
                        if child.is_dir() and not child.is_symlink():
                            shutil.rmtree(str(child))
                        else:
                            child.unlink()
                    except OSError:
                        pass
            ensure_directories()
            write_json(PERMISSIONS_FILE, {})
            write_json(FILE_META_FILE, {})
        finally:
            lock.release()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
