"""Proxy server: coordinates sessions, permissions, locking, storage and logs."""

import os
import shutil
import time

from distributed_fs import oplog, permissions, registry, settings
from distributed_fs.errors import (
    AuthenticationError,
    FileBusy,
    FileNotFound,
    FSError,
    InvalidArgument,
    NotLoggedIn,
)
from distributed_fs.locking import FileLock
from distributed_fs.paths import CLIENTS_DIR, LOGS_DIR, SERVERS_DIR, ensure_base_dirs
from distributed_fs.permissions import OP_DELETE, OP_READ, OP_WRITE
from distributed_fs.settings import PERMISSION_LEVELS
from distributed_fs.storage import StorageCluster, sha256_hex


class Proxy:
    def __init__(self):
        ensure_base_dirs()
        settings.ensure_default_config()
        self.system_config = settings.load_system_config()
        self.cluster = StorageCluster(self.system_config["storage_servers"])
        self.cluster.ensure()

    # ------------------------------------------------------------ helpers

    @property
    def max_file_size(self):
        return int(self.system_config.get("max_file_size", 500 * 1024))

    @property
    def operation_timeout(self):
        return float(self.system_config.get("operation_timeout", 30))

    def _session(self, session_id):
        info = registry.get_session(session_id)
        if info is None:
            raise NotLoggedIn("Not logged in. Please login first.")
        return info

    def _exclusive(self, file_id, client_id, operation, username, target, fn):
        """Run a write-type operation under the per-file lock and queue record."""
        entry_id = registry.enqueue(file_id, client_id, operation)
        lock = FileLock(f"file_{file_id}", owner=client_id, timeout=self.operation_timeout)
        if not lock.try_acquire():
            registry.set_queue_status(file_id, entry_id, "rejected")
            oplog.log_operation(username, operation, target, "BUSY", reason="file_locked")
            raise FileBusy("File is being written by another process, please retry later.")
        try:
            registry.set_queue_status(file_id, entry_id, "running")
            result = fn()
            registry.set_queue_status(file_id, entry_id, "done")
            return result
        except Exception as exc:
            registry.set_queue_status(file_id, entry_id, "failed")
            if isinstance(exc, FSError):
                oplog.log_operation(username, operation, target, "FAILURE", reason=exc.message)
            raise
        finally:
            lock.release()

    # ------------------------------------------------------------ sessions

    def login(self, username, password, client_id=None):
        users = settings.load_users()
        entry = users.get(username) if isinstance(username, str) else None
        if not isinstance(entry, dict) or entry.get("password") != password:
            oplog.log_operation(username or "-", "LOGIN_FAILED", "-", "FAILURE")
            raise AuthenticationError("Login failed: invalid username or password.")
        pid = os.getpid()
        client_id = client_id or f"client_{pid}"
        session_id = registry.register_session(
            username, client_id, int(self.system_config["max_clients"]), pid
        )
        if session_id is None:
            oplog.log_operation(username, "LOGIN_REJECTED", "-", "FAILURE", reason="max_clients")
            raise FSError("Maximum number of clients reached.")
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", client=client_id)
        return session_id

    def logout(self, session_id):
        info = self._session(session_id)
        registry.remove_session(session_id)
        oplog.log_operation(info["username"], "LOGOUT", "-", "SUCCESS", client=info["client_id"])

    # --------------------------------------------------------- file ops

    def create_file(self, session_id, file_name, permission):
        info = self._session(session_id)
        user = info["username"]
        registry.validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise InvalidArgument("Invalid permission. Choose full, writable, readonly or private.")
        file_id = registry.make_file_id(user, file_name)

        def _do():
            data = b""
            written = self.cluster.replicate_write(user, file_id, data)
            now = time.time()
            meta = {
                "name": file_name,
                "owner": user,
                "permission": permission,
                "created": now,
                "modified": now,
                "size": 0,
                "version": 1,
                "checksum": sha256_hex(data),
                "replicas": written,
            }

            def add(files):
                if file_id in files:
                    raise FSError("File already exists.")
                files[file_id] = meta

            registry.modify_index(add)
            registry.modify_permissions(lambda perms: perms.__setitem__(file_id, permission))
            oplog.log_operation(user, "CREATE_FILE", file_name, "SUCCESS",
                                permission=permission, file_id=file_id)
            return written

        self._exclusive(file_id, info["client_id"], "CREATE_FILE", user, file_name, _do)

    def read_file(self, session_id, file_name):
        info = self._session(session_id)
        user = info["username"]
        file_id, meta = permissions.authorize(user, file_name, OP_READ)
        owner = meta["owner"]
        checksum = meta.get("checksum")
        data = self.cluster.read_verified(owner, file_id, checksum)
        if data is None:
            oplog.log_operation(user, "READ_FILE", file_name, "FAILURE", reason="no_healthy_replica")
            raise FSError("No healthy replica available for this file.")
        repaired = self.cluster.repair(owner, file_id, checksum)
        if repaired:
            oplog.log_operation(user, "RECOVER_REPLICA", file_name, "SUCCESS",
                                servers=",".join(repaired))
        oplog.log_operation(user, "READ_FILE", file_name, "SUCCESS", file_id=file_id)
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        info = self._session(session_id)
        user = info["username"]
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise InvalidArgument("File exceeds the maximum size of 500KB.")
        file_id, _meta = permissions.authorize(user, file_name, OP_WRITE)

        def _do():
            current = registry.load_index().get(file_id)
            if current is None:
                raise FileNotFound("File not found.")
            written = self.cluster.replicate_write(current["owner"], file_id, data)

            def update(files):
                entry = files.get(file_id)
                if entry is None:
                    raise FileNotFound("File not found.")
                entry["size"] = len(data)
                entry["checksum"] = sha256_hex(data)
                entry["version"] = int(entry.get("version", 1)) + 1
                entry["replicas"] = written
                entry["modified"] = time.time()

            registry.modify_index(update)
            oplog.log_operation(user, "WRITE_FILE", file_name, "SUCCESS",
                                file_id=file_id, replicas=",".join(written))
            return written

        return self._exclusive(file_id, info["client_id"], "WRITE_FILE", user, file_name, _do)

    def delete_file(self, session_id, file_name):
        info = self._session(session_id)
        user = info["username"]
        file_id, meta = permissions.authorize(user, file_name, OP_DELETE)
        owner = meta["owner"]

        def _do():
            self.cluster.remove_replicas(owner, file_id)

            def drop(files):
                if file_id not in files:
                    raise FileNotFound("File not found.")
                del files[file_id]

            registry.modify_index(drop)
            registry.modify_permissions(lambda perms: perms.pop(file_id, None))
            oplog.log_operation(user, "DELETE_FILE", file_name, "SUCCESS", file_id=file_id)

        self._exclusive(file_id, info["client_id"], "DELETE_FILE", user, file_name, _do)

    def search(self, session_id, keyword):
        info = self._session(session_id)
        needle = keyword.lower()
        found = self.cluster.scan_all()
        results = [(fid, found[fid]) for fid in sorted(found) if needle in fid.lower()]
        oplog.log_operation(info["username"], "SEARCH", keyword, "SUCCESS", matches=len(results))
        return results

    def list_files(self, session_id, target_user=None):
        info = self._session(session_id)
        user = info["username"]
        target = target_user or user
        rows = []
        for fid, meta in sorted(registry.load_index().items()):
            owner = meta.get("owner")
            if owner != target:
                continue
            level = registry.get_permission(fid, meta)
            if not permissions.is_allowed(level, owner == user, OP_READ):
                continue
            rows.append({
                "file_id": fid,
                "name": meta.get("name", fid),
                "owner": owner,
                "permission": level,
                "size": meta.get("size", 0),
                "servers": self.cluster.locate(owner, fid),
            })
        oplog.log_operation(user, "LIST_FILES", target, "SUCCESS", count=len(rows))
        return rows

    # ----------------------------------------------------- system ops

    def integrity_check(self, session_id=None):
        results = []
        for fid, meta in sorted(registry.load_index().items()):
            owner = meta.get("owner")
            checksum = meta.get("checksum")
            states = self.cluster.replica_states(owner, fid, checksum)
            repaired = []
            if states and all(v == "ok" for v in states.values()):
                result = "consistent"
            elif any(v == "ok" for v in states.values()):
                repaired = self.cluster.repair(owner, fid, checksum)
                states = self.cluster.replica_states(owner, fid, checksum)
                if states and all(v == "ok" for v in states.values()):
                    result = "recovered" if repaired else "consistent"
                else:
                    result = "degraded"
            else:
                result = "unavailable" if states and all(v == "offline" for v in states.values()) else "lost"
            if repaired:
                oplog.log_operation(None, "RECOVER_REPLICA", fid, "SUCCESS",
                                    servers=",".join(repaired))
            oplog.log_operation(None, "INTEGRITY_CHECK", fid, result.upper())
            results.append({
                "file_id": fid,
                "name": meta.get("name", fid),
                "owner": owner,
                "states": states,
                "repaired": repaired,
                "result": result,
            })
        return results

    def status(self):
        index = registry.load_index()
        distribution = {}
        for fid, meta in sorted(index.items()):
            distribution[fid] = self.cluster.locate(meta.get("owner"), fid)
        sessions = registry.list_sessions()
        return {
            "active_sessions": [
                {"username": s.get("username"), "client_id": s.get("client_id"),
                 "session_id": s.get("session_id")}
                for s in sessions
            ],
            "max_clients": int(self.system_config["max_clients"]),
            "servers": self.cluster.status(),
            "files": distribution,
        }

    def init_system(self):
        ensure_base_dirs()
        settings.ensure_default_config()
        self.cluster.ensure()
        oplog.log_operation(None, "INIT_SYSTEM", "-", "SUCCESS")

    def cleanup_system(self):
        """Delete data in servers/, clients/ and logs/; keep config/."""
        for root in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(root):
                continue
            for entry in os.listdir(root):
                path = os.path.join(root, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_base_dirs()
        self.cluster.ensure()
        oplog.log_operation(None, "CLEANUP", "-", "SUCCESS")
