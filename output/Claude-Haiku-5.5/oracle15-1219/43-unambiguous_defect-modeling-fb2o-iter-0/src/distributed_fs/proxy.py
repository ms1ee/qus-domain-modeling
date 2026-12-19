"""Proxy server: sessions, permissions, storage coordination and file operations."""
import os
import shutil
import time
import uuid

from distributed_fs.auth import SessionStore, UserStore
from distributed_fs.config import (CLIENTS_DIR, DEFAULT_PERMISSION, FILE_META_FILE, LOGS_DIR,
                                   PERMISSIONS_FILE, PERMISSION_LEVELS, SERVERS_DIR, TEMP_DIR,
                                   ensure_layout, load_system_config)
from distributed_fs.errors import LockBusyError, ProxyError
from distributed_fs.filelock import locked
from distributed_fs.oplog import log_operation
from distributed_fs.permissions import JsonRegistry, check_permission, is_allowed
from distributed_fs.storage import (DOWN, StorageCluster, good_data, needs_repair,
                                    sha256_bytes)
from distributed_fs.utils import (make_file_id, now_str, read_json, validate_file_name,
                                  write_json)

READ_RETRIES = 5
READ_RETRY_DELAY = 0.1
REPAIR_WAIT_SECONDS = 5


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_clients = int(self.system_config["max_clients"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.cache_size = int(self.system_config["cache_size"])
        self.users = UserStore()
        self.sessions = SessionStore(self.max_clients, self.timeout)
        self.cluster = StorageCluster(self.system_config["storage_servers"])
        self.permissions = JsonRegistry(PERMISSIONS_FILE, "permissions", self.timeout)
        self.meta = JsonRegistry(FILE_META_FILE, "file_meta", self.timeout)

    # ------------------------------------------------------------------ sessions
    def login(self, username, password, client_id=None):
        client_id = client_id or f"client_{os.getpid()}"
        if not self.users.authenticate(username, password):
            log_operation(str(username), "LOGIN_FAILED", "-", "FAILED: invalid credentials")
            raise ProxyError("Invalid username or password.")
        session_id = self.sessions.create(username, client_id, os.getpid())
        if session_id is None:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED: maximum clients reached")
            raise ProxyError("Maximum number of clients reached.")
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        record = self.sessions.remove(session_id) if session_id else None
        if record is None:
            raise ProxyError("Not logged in.")
        log_operation(record["username"], "LOGOUT", "-", "SUCCESS")
        return record["username"]

    def _session(self, session_id):
        if not session_id:
            raise ProxyError("Please login first.")
        record = self.sessions.get(session_id)
        if record is None:
            raise ProxyError("Session is invalid or expired. Please login again.")
        return record

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _lock_name(file_id):
        return "file_" + file_id

    def _scan(self):
        self.cluster.refresh()
        return self.cluster.scan()

    def _resolve(self, user, file_name):
        files = self._scan()
        own_id = make_file_id(user, file_name)
        if own_id in files:
            return files[own_id]
        others = sorted((info for info in files.values() if info["file_name"] == file_name),
                        key=lambda item: item["owner"])
        return others[0] if others else None

    def _find(self, user, file_name, operation):
        info = self._resolve(user, file_name)
        if info is None:
            log_operation(user, operation, file_name, "FAILED: file not found")
            raise ProxyError("File not found.")
        return info

    def _level(self, file_id):
        value = self.permissions.get(file_id)
        return value if value in PERMISSION_LEVELS else DEFAULT_PERMISSION

    def _authorize(self, user, owner, file_id, level, action, operation):
        if check_permission(user, owner, file_id, level, action):
            return
        log_operation(user, operation, file_id, "DENIED: Permission denied.", level)
        raise ProxyError("Permission denied.")

    def _ensure_meta(self, owner, file_id):
        meta = self.meta.get(file_id)
        if isinstance(meta, dict) and "checksum" in meta:
            return meta
        data = self.cluster.read_any(owner, file_id)
        if data is None:
            raise ProxyError("File not found.")
        now = now_str()
        meta = {"owner": owner, "size": len(data), "checksum": sha256_bytes(data),
                "created_at": now, "updated_at": now}
        self.meta.set(file_id, meta)
        if self.permissions.get(file_id) is None:
            self.permissions.set(file_id, DEFAULT_PERMISSION)
        return meta

    def _read_verified(self, owner, file_id):
        """Return verified content; repair degraded replicas under the file lock."""
        for _ in range(READ_RETRIES):
            meta = self._ensure_meta(owner, file_id)
            statuses = self.cluster.inspect(owner, file_id, meta["checksum"])
            good = good_data(statuses)
            if good is not None and not needs_repair(statuses):
                return good
            if good is None:
                time.sleep(READ_RETRY_DELAY)
                continue
            try:
                with locked(self._lock_name(file_id), self.timeout, REPAIR_WAIT_SECONDS):
                    fresh_meta = self.meta.get(file_id) or meta
                    repaired_good, _, repaired = self.cluster.repair(
                        owner, file_id, fresh_meta["checksum"])
            except LockBusyError:
                return good
            if repaired:
                log_operation("system", "REPLICA_RECOVERY", file_id,
                              "SUCCESS: restored on " + ",".join(repaired))
            if repaired_good is not None:
                return repaired_good
        raise ProxyError("File data unavailable: no healthy replica found.")

    def _enqueue(self, rec, operation, target, params):
        now = time.time()
        name = (f"queue_{rec['client_id']}_{int(now * 1000)}_"
                f"{uuid.uuid4().hex[:6]}_{operation}.json")
        path = os.path.join(TEMP_DIR, name)
        write_json(path, {
            "client_id": rec["client_id"],
            "username": rec["username"],
            "request_timestamp": now,
            "request_time": now_str(),
            "operation": operation,
            "target": target,
            "params": params,
            "status": "PENDING",
        })
        return path

    @staticmethod
    def _complete(path, status):
        entry = read_json(path, None)
        if isinstance(entry, dict):
            entry["status"] = status
            entry["completed_at"] = now_str()
            write_json(path, entry)

    def _guarded(self, rec, operation, file_id, params, body):
        """Run a mutating operation under the exclusive file lock with a queue record."""
        user = rec["username"]
        queue_path = self._enqueue(rec, operation, file_id, params)
        try:
            with locked(self._lock_name(file_id), self.timeout, 0.0):
                result = body()
        except LockBusyError:
            self._complete(queue_path, "REJECTED")
            log_operation(user, operation, file_id,
                          "FAILED: file is being written by another process")
            raise
        except Exception as exc:
            self._complete(queue_path, "FAILED")
            log_operation(user, operation, file_id, f"FAILED: {exc}")
            raise
        self._complete(queue_path, "DONE")
        return result

    # ------------------------------------------------------------ file operations
    def create_file(self, session_id, file_name, permission=DEFAULT_PERMISSION):
        rec = self._session(session_id)
        user = rec["username"]
        validate_file_name(file_name)
        permission = str(permission).lower()
        if permission not in PERMISSION_LEVELS:
            log_operation(user, "CREATE_FILE", file_name, "FAILED: invalid permission", permission)
            raise ProxyError("Invalid permission. Use one of: full, writable, readonly, private.")
        file_id = make_file_id(user, file_name)

        def body():
            if file_id in self._scan():
                raise ProxyError("File already exists.")
            written = self.cluster.write_replicas(user, file_id, b"")
            if not written:
                raise ProxyError("No storage server is available.")
            now = now_str()
            self.meta.set(file_id, {"owner": user, "size": 0, "checksum": sha256_bytes(b""),
                                    "created_at": now, "updated_at": now})
            self.permissions.set(file_id, permission)
            log_operation(user, "CREATE_FILE", file_id, "SUCCESS", permission)
            return "File created successfully."

        return self._guarded(rec, "CREATE_FILE", file_id, {"permission": permission}, body)

    def read_file(self, session_id, file_name):
        rec = self._session(session_id)
        user = rec["username"]
        info = self._find(user, file_name, "READ_FILE")
        owner, file_id = info["owner"], info["file_id"]
        level = self._level(file_id)
        self._authorize(user, owner, file_id, level, "read", "READ_FILE")
        data = self._read_verified(owner, file_id)
        log_operation(user, "READ_FILE", file_id, "SUCCESS", level)
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        rec = self._session(session_id)
        user = rec["username"]
        data = str(content).encode("utf-8")
        limit_kb = self.max_file_size // 1024
        if len(data) > self.max_file_size:
            log_operation(user, "WRITE_FILE", file_name, f"FAILED: content exceeds {limit_kb}KB")
            raise ProxyError(f"File content exceeds the {limit_kb}KB limit.")
        info = self._find(user, file_name, "WRITE_FILE")
        owner, file_id = info["owner"], info["file_id"]
        level = self._level(file_id)
        self._authorize(user, owner, file_id, level, "write", "WRITE_FILE")

        def body():
            written = self.cluster.write_replicas(owner, file_id, data)
            if not written:
                raise ProxyError("No storage server is available.")
            now = now_str()
            meta = self.meta.get(file_id) or {}
            meta.update({"owner": owner, "size": len(data),
                         "checksum": sha256_bytes(data), "updated_at": now})
            meta.setdefault("created_at", now)
            self.meta.set(file_id, meta)
            log_operation(user, "WRITE_FILE", file_id,
                          f"SUCCESS: replicas={len(written)}", level)
            return "File written successfully."

        return self._guarded(rec, "WRITE_FILE", file_id, {"size": len(data)}, body)

    def delete_file(self, session_id, file_name):
        rec = self._session(session_id)
        user = rec["username"]
        info = self._find(user, file_name, "DELETE_FILE")
        owner, file_id = info["owner"], info["file_id"]
        level = self._level(file_id)
        self._authorize(user, owner, file_id, level, "delete", "DELETE_FILE")

        def body():
            self.cluster.delete_replicas(owner, file_id)
            self.meta.remove(file_id)
            self.permissions.remove(file_id)
            log_operation(user, "DELETE_FILE", file_id, "SUCCESS", level)
            return "File deleted successfully."

        return self._guarded(rec, "DELETE_FILE", file_id, {}, body)

    def list_files(self, session_id, owner=None):
        rec = self._session(session_id)
        user = rec["username"]
        target_owner = owner or user
        result = []
        for file_id, info in sorted(self._scan().items()):
            if info["owner"] != target_owner:
                continue
            level = self._level(file_id)
            if not is_allowed(user, info["owner"], level, "read"):
                continue
            meta = self.meta.get(file_id) or {}
            result.append({
                "file_id": file_id,
                "file_name": info["file_name"],
                "owner": info["owner"],
                "level": level,
                "size": meta.get("size", "?"),
                "servers": sorted(info["servers"]),
            })
        return sorted(result, key=lambda item: item["file_name"])

    def search(self, session_id, keyword):
        rec = self._session(session_id)
        user = rec["username"]
        needle = str(keyword).lower()
        matches = []
        for file_id, info in sorted(self._scan().items()):
            if needle not in info["file_name"].lower():
                continue
            level = self._level(file_id)
            if not is_allowed(user, info["owner"], level, "read"):
                continue
            matches.append({
                "file_id": file_id,
                "file_name": info["file_name"],
                "owner": info["owner"],
                "level": level,
                "servers": sorted(info["servers"]),
            })
        log_operation(user, "SEARCH_FILE", keyword, f"SUCCESS: matches={len(matches)}")
        return matches

    # ------------------------------------------------------------ system operations
    def integrity_check(self):
        self.cluster.refresh()
        report = []
        for file_id, info in sorted(self.cluster.scan().items()):
            owner = info["owner"]
            entry = {"file_id": file_id, "owner": owner, "file_name": info["file_name"]}
            try:
                with locked(self._lock_name(file_id), self.timeout, REPAIR_WAIT_SECONDS):
                    meta = self._ensure_meta(owner, file_id)
                    good, statuses, repaired = self.cluster.repair(owner, file_id,
                                                                   meta["checksum"])
            except LockBusyError:
                entry.update(state="BUSY", replicas={}, repaired=[])
                report.append(entry)
                continue
            except ProxyError:
                entry.update(state="LOST", replicas={}, repaired=[])
                report.append(entry)
                continue
            replicas = {name: status for name, status, _ in statuses}
            if good is None:
                state = "LOST"
            elif repaired:
                state = "REPAIRED"
            elif any(status == DOWN for status in replicas.values()):
                state = "DEGRADED"
            elif all(status == "OK" for status in replicas.values()):
                state = "CONSISTENT"
            else:
                state = "DEGRADED"
            entry.update(state=state, replicas=replicas, repaired=repaired)
            report.append(entry)
        log_operation("system", "INTEGRITY_CHECK", "-", f"SUCCESS: files={len(report)}")
        return report

    def status(self):
        self.cluster.refresh()
        sessions = self.sessions.active()
        clients = [{
            "client_id": rec.get("client_id"),
            "username": rec.get("username"),
            "login_status": rec.get("login_status", "online"),
            "login_time": rec.get("login_time"),
        } for _, rec in sorted(sessions.items(), key=lambda item: str(item[1].get("client_id")))]
        files = [{"file_id": file_id, "owner": info["owner"], "servers": sorted(info["servers"])}
                 for file_id, info in sorted(self.cluster.scan().items())]
        return {
            "clients": clients,
            "max_clients": self.max_clients,
            "servers": self.cluster.status_report(),
            "files": files,
        }

    def config_info(self):
        return {
            "storage_server_count": len(self.cluster.servers),
            "max_clients": self.max_clients,
            "cache_capacity": self.cache_size,
            "operation_timeout": self.timeout,
            "max_file_size_kb": self.max_file_size // 1024,
        }

    def init_system(self):
        ensure_layout()
        return "System initialized."

    def cleanup_system(self):
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                path = os.path.join(directory, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_layout()
        return "System cleaned up."
