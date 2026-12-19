"""Proxy server: authenticates users, enforces permissions, coordinates storage."""
import os
import shutil
import time

from distributed_fs.config import (
    CLIENTS_DIR,
    DEFAULT_SYSTEM,
    DEFAULT_USERS,
    LOGS_DIR,
    METADATA_FILE,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    SYSTEM_FILE,
    USERS_FILE,
    ensure_directories,
)
from distributed_fs.permissions import PermissionManager, is_allowed
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster, sha256_text
from distributed_fs.utils import (
    FileLock,
    FileSystemError,
    complete_queue_entry,
    log_operation,
    read_json,
    record_queue_entry,
    update_json,
    write_json,
)


def _check_name(name):
    if (not name or name in (".", "..") or "/" in name or "\\" in name
            or len(name) > 128):
        raise FileSystemError("Invalid file name.")


def _clear(table):
    table.clear()


class Proxy:
    def __init__(self):
        ensure_directories()
        self._ensure_default_configs()
        self.system_config = self._load_system_config()
        self.sessions = SessionManager(self.system_config["max_clients"])
        self.permissions = PermissionManager()
        self.storage = StorageCluster(self.system_config["server_list"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ----- configuration -------------------------------------------------
    @staticmethod
    def _ensure_default_configs():
        if not os.path.exists(USERS_FILE):
            write_json(USERS_FILE, DEFAULT_USERS)
        if not os.path.exists(SYSTEM_FILE):
            write_json(SYSTEM_FILE, DEFAULT_SYSTEM)
        for path in (PERMISSIONS_FILE, METADATA_FILE):
            if not os.path.exists(path):
                write_json(path, {})

    @staticmethod
    def _load_system_config():
        config = read_json(SYSTEM_FILE, DEFAULT_SYSTEM)
        merged = read_json(SYSTEM_FILE, DEFAULT_SYSTEM)  # fresh copy of defaults
        merged = dict(DEFAULT_SYSTEM) if not isinstance(merged, dict) else merged
        base = read_json(os.devnull, DEFAULT_SYSTEM)  # placeholder to get a copy
        base = dict(base) if isinstance(base, dict) else {}
        base.update(DEFAULT_SYSTEM)
        if isinstance(config, dict):
            base.update(config)
        base["server_list"] = list(base.get("server_list", DEFAULT_SYSTEM["server_list"]))
        return base

    def initialize(self):
        ensure_directories()
        self._ensure_default_configs()
        log_operation("system", "INIT_SYSTEM", "-", "SUCCESS")

    def get_config(self):
        cfg = self.system_config
        return {
            "storage_server_count": len(cfg["server_list"]),
            "server_list": list(cfg["server_list"]),
            "max_clients": cfg["max_clients"],
            "cache_size": cfg["cache_size"],
            "operation_timeout": cfg["operation_timeout"],
            "max_file_size_kb": int(cfg["max_file_size"]) // 1024,
        }

    # ----- helpers -------------------------------------------------------
    def _require_session(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FileSystemError("Please login first.")
        return session["username"], session["client_id"]

    def _resolve(self, username, file_name):
        """Own file first; otherwise another user's file with that name."""
        index = self.storage.list_index()
        own = f"{username}_{file_name}"
        if own in index:
            return own, username
        for ident, info in sorted(index.items()):
            owner = info["owner"]
            if ident == f"{owner}_{file_name}":
                return ident, owner
        return None, None

    def _authorize(self, username, owner, identifier, operation):
        if not self.permissions.check(username, owner, identifier, operation):
            raise FileSystemError("Permission denied.")

    @staticmethod
    def _get_meta(identifier):
        table = read_json(METADATA_FILE, {})
        entry = table.get(identifier) if isinstance(table, dict) else None
        return entry if isinstance(entry, dict) else {}

    @staticmethod
    def _put_meta(identifier, entry):
        def updater(table):
            if entry is None:
                table.pop(identifier, None)
            else:
                table[identifier] = entry

        update_json(METADATA_FILE, {}, updater, "metadata")

    def _locked_operation(self, username, client_id, operation, identifier, action):
        """Run a mutating operation under the per-file lock with queue bookkeeping."""
        lock = FileLock(f"file_{identifier}")
        if not lock.try_acquire(owner=username):
            log_operation(username, operation, identifier, "BUSY",
                          "file is being written by another process")
            raise FileSystemError(
                "File is being written by another process, please retry later.")
        queue_path = record_queue_entry(client_id, operation, identifier)
        try:
            result = action()
        except FileSystemError as exc:
            complete_queue_entry(queue_path, "failed")
            log_operation(username, operation, identifier, "FAILURE", str(exc))
            raise
        except OSError as exc:
            complete_queue_entry(queue_path, "failed")
            log_operation(username, operation, identifier, "FAILURE", str(exc))
            raise FileSystemError(f"Storage error: {exc}")
        else:
            complete_queue_entry(queue_path, "completed")
            log_operation(username, operation, identifier, "SUCCESS")
            return result
        finally:
            lock.release()

    def _repair_or_scan(self, owner, identifier, expected_hash):
        """Repair replicas when no writer is active; otherwise only inspect them."""
        lock = FileLock(f"file_{identifier}")
        if lock.try_acquire(owner="repair"):
            try:
                results, good = self.storage.repair(owner, identifier, expected_hash)
            finally:
                lock.release()
            for server, status in results.items():
                if status == "recovered":
                    log_operation("system", "RECOVER_REPLICA", identifier,
                                  "SUCCESS", f"server={server}")
            return results, good
        return self.storage.scan(owner, identifier, expected_hash)

    # ----- user session --------------------------------------------------
    def login(self, username, password, client_id="client_unknown"):
        users = read_json(USERS_FILE, DEFAULT_USERS)
        info = users.get(username) if isinstance(users, dict) else None
        if not isinstance(info, dict) or info.get("password") != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise FileSystemError("Login failed: invalid username or password.")
        try:
            session_id = self.sessions.create(client_id, username)
        except FileSystemError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client_id={client_id}")
        return session_id

    def logout(self, session_id):
        session = self.sessions.get(session_id)
        if session is None:
            raise FileSystemError("Not logged in.")
        self.sessions.end(session_id)
        log_operation(session["username"], "LOGOUT", "-", "SUCCESS")

    # ----- file operations -----------------------------------------------
    def read_file(self, session_id, file_name):
        username, _ = self._require_session(session_id)
        _check_name(file_name)
        identifier, owner = self._resolve(username, file_name)
        if identifier is None:
            log_operation(username, "READ_FILE", file_name, "FAILURE", "file not found")
            raise FileSystemError("File not found.")
        self._authorize(username, owner, identifier, "read")
        expected = self._get_meta(identifier).get("sha256")
        results, good = self._repair_or_scan(owner, identifier, expected)
        if good is None:
            log_operation(username, "READ_FILE", identifier, "FAILURE", "no intact replica")
            raise FileSystemError("No intact replica available for this file.")
        log_operation(username, "READ_FILE", identifier, "SUCCESS", "source=storage")
        return good

    def check_read_permission(self, session_id, file_name):
        """Verify that the session may read file_name (used for cache hits)."""
        username, _ = self._require_session(session_id)
        _check_name(file_name)
        identifier, owner = self._resolve(username, file_name)
        if identifier is None:
            raise FileSystemError("File not found.")
        self._authorize(username, owner, identifier, "read")
        return identifier

    def create_file(self, session_id, file_name, permission):
        username, client_id = self._require_session(session_id)
        _check_name(file_name)
        if permission not in PERMISSION_LEVELS:
            log_operation(username, "CREATE_FILE", file_name, "FAILURE",
                          "invalid permission level")
            raise FileSystemError("Invalid permission level.")
        identifier = f"{username}_{file_name}"

        def action():
            if self.storage.exists(username, identifier):
                raise FileSystemError("File already exists.")
            self.storage.write_replicas(username, identifier, "")
            self.permissions.set_level(identifier, permission)
            now = time.time()
            self._put_meta(identifier, {"owner": username, "created": now,
                                        "updated": now, "size": 0,
                                        "sha256": sha256_text("")})
            return identifier

        return self._locked_operation(username, client_id, "CREATE_FILE",
                                      identifier, action)

    def write_file(self, session_id, file_name, content):
        username, client_id = self._require_session(session_id)
        _check_name(file_name)
        identifier, owner = self._resolve(username, file_name)
        if identifier is None:
            log_operation(username, "WRITE_FILE", file_name, "FAILURE", "file not found")
            raise FileSystemError("File not found.")
        self._authorize(username, owner, identifier, "write")
        size = len(content.encode("utf-8"))
        if size > self.max_file_size:
            log_operation(username, "WRITE_FILE", identifier, "FAILURE", "size limit")
            raise FileSystemError("File size exceeds 500KB limit.")

        def action():
            self.storage.write_replicas(owner, identifier, content)
            now = time.time()
            meta = self._get_meta(identifier)
            self._put_meta(identifier, {"owner": owner,
                                        "created": meta.get("created", now),
                                        "updated": now, "size": size,
                                        "sha256": sha256_text(content)})

        self._locked_operation(username, client_id, "WRITE_FILE", identifier, action)

    def delete_file(self, session_id, file_name):
        username, client_id = self._require_session(session_id)
        _check_name(file_name)
        identifier, owner = self._resolve(username, file_name)
        if identifier is None:
            log_operation(username, "DELETE_FILE", file_name, "FAILURE", "file not found")
            raise FileSystemError("File not found.")
        self._authorize(username, owner, identifier, "delete")

        def action():
            self.storage.delete_replicas(owner, identifier)
            self.permissions.remove(identifier)
            self._put_meta(identifier, None)

        self._locked_operation(username, client_id, "DELETE_FILE", identifier, action)

    def search(self, session_id, keyword):
        username, _ = self._require_session(session_id)
        needle = keyword.lower()
        results = []
        for identifier, info in sorted(self.storage.list_index().items()):
            owner = info["owner"]
            name = identifier[len(owner) + 1:]
            if needle not in name.lower():
                continue
            level = self.permissions.get_level(identifier)
            if not is_allowed(username, owner, level, "read"):
                continue
            results.append({"file": name, "owner": owner, "identifier": identifier,
                            "permission": level, "servers": list(info["servers"])})
        log_operation(username, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id):
        username, _ = self._require_session(session_id)
        index = self.storage.list_index()
        rows = []
        for identifier, info in sorted(index.items()):
            if info["owner"] != username:
                continue
            meta = self._get_meta(identifier)
            rows.append({
                "file": identifier[len(username) + 1:],
                "identifier": identifier,
                "permission": self.permissions.get_level(identifier),
                "size": meta.get("size"),
                "servers": list(info["servers"]),
                "unavailable": [s for s in self.storage.servers
                                if not self.storage.is_healthy(s)],
            })
        log_operation(username, "LIST_FILES", "-", "SUCCESS", f"files={len(rows)}")
        return rows

    # ----- system-wide operations ----------------------------------------
    def integrity_check(self):
        index = self.storage.list_index()
        metadata = read_json(METADATA_FILE, {})
        if not isinstance(metadata, dict):
            metadata = {}
        report = []
        for identifier, info in sorted(index.items()):
            owner = info["owner"]
            expected = metadata.get(identifier, {}).get("sha256")
            results, good = self._repair_or_scan(owner, identifier, expected)
            statuses = set(results.values())
            if good is None:
                overall = "UNRECOVERABLE"
            elif statuses == {"ok"}:
                overall = "CONSISTENT"
            elif "recovered" in statuses:
                overall = "REPAIRED"
            else:
                overall = "DEGRADED"
            report.append({"file": identifier[len(owner) + 1:], "identifier": identifier,
                           "owner": owner, "replicas": results, "status": overall})
        for identifier, meta in sorted(metadata.items()):
            if identifier in index or not isinstance(meta, dict):
                continue
            owner = meta.get("owner", "unknown")
            name = identifier[len(owner) + 1:] if identifier.startswith(owner + "_") else identifier
            results, _ = self.storage.scan(owner, identifier, meta.get("sha256"))
            overall = "UNAVAILABLE" if "unavailable" in results.values() else "LOST"
            report.append({"file": name, "identifier": identifier, "owner": owner,
                           "replicas": results, "status": overall})
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}")
        return report

    def status(self):
        index = self.storage.list_index()
        servers = {}
        for server in self.storage.servers:
            healthy = self.storage.is_healthy(server)
            servers[server] = {
                "status": "healthy" if healthy else "unavailable",
                "files": sum(1 for info in index.values() if server in info["servers"]),
            }
        distribution = [{"file": identifier, "owner": info["owner"],
                         "servers": list(info["servers"])}
                        for identifier, info in sorted(index.items())]
        return {
            "active_clients": self.sessions.list_active(),
            "servers": servers,
            "files": distribution,
        }

    def cleanup(self):
        """Delete all user data (servers/, clients/, logs/ contents).

        Configuration files in config/ are kept; only file metadata and
        permission entries (which describe the deleted data) are emptied.
        """
        for directory in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_directories()
        update_json(METADATA_FILE, {}, _clear, "metadata")
        update_json(PERMISSIONS_FILE, {}, _clear, "permissions")
        log_operation("system", "CLEANUP", "-", "SUCCESS")
