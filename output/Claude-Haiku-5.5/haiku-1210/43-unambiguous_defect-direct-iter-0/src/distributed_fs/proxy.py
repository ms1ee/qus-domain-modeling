"""Proxy server: the middle tier between clients and storage servers.

Handles authentication and sessions, permission checks, operation queueing,
per-file write locks, replication, recovery, integrity checks and status reporting.
"""

import copy
import os
import re
import time

from distributed_fs import config_store, opqueue, oplog, paths
from distributed_fs.catalog import Catalog
from distributed_fs.errors import ProxyError
from distributed_fs.filelock import FileLock
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageManager, checksum

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
NAME_PATTERN = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]{0,63}$")
BUSY_WRITE_MESSAGE = "File is being written by another process, please retry later."


def _now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        paths.ensure_layout()
        config_store.ensure_default_config()
        self.users = config_store.load_users()
        self.system_config = config_store.load_system()
        self.servers = list(self.system_config["storage_servers"])
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageManager(self.servers)
        self.catalog = Catalog(paths.INDEX_FILE)
        self.sessions = SessionStore(
            path=paths.SESSIONS_FILE,
            lock_path=paths.SESSIONS_LOCK,
            max_clients=int(self.system_config["max_clients"]),
            timeout=self.timeout,
        )

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        if not session_id:
            raise ProxyError("Not logged in. Use: login <username> <password>")
        session = self.sessions.get(session_id)
        if session is None:
            raise ProxyError("Session is invalid or expired. Please login again.")
        return session["username"], session["client_id"]

    def _catalog_lock(self):
        return FileLock(paths.CATALOG_LOCK, stale_after=self.timeout, wait=self.timeout)

    def _lock_path(self, identifier):
        return os.path.join(paths.TEMP_DIR, f"{identifier}.lock")

    def _file_lock(self, identifier, wait=0.0):
        return FileLock(self._lock_path(identifier), stale_after=self.timeout, wait=wait,
                        busy_message=BUSY_WRITE_MESSAGE)

    @staticmethod
    def _validate_name(name):
        if not isinstance(name, str) or not NAME_PATTERN.match(name):
            raise ProxyError("Invalid file name. Use letters, digits, '_', '-', '.' (max 64 characters).")

    @staticmethod
    def _allowed(user, owner, identifier, op, permissions):
        """Permission matrix: owner has everything; others depend on the file's level."""
        if user == owner:
            return True
        level = permissions.get(identifier, "private")
        if level == "full":
            return op in ("READ", "WRITE", "DELETE")
        if level == "writable":
            return op in ("READ", "WRITE")
        if level == "readonly":
            return op == "READ"
        return False

    def _locate(self, user, name, op):
        """Resolve a file name (own file first, then another user's) and verify permission."""
        self._validate_name(name)
        files = self.catalog.load()
        permissions = config_store.load_permissions()
        own = f"{user}_{name}"
        if own in files:
            identifier = own
        else:
            candidates = sorted(i for i, m in files.items() if m.get("name") == name)
            if not candidates:
                raise ProxyError("File not found.")
            identifier = next(
                (c for c in candidates
                 if self._allowed(user, files[c]["owner"], c, op, permissions)),
                candidates[0],
            )
        meta = files[identifier]
        level = permissions.get(identifier, "private")
        allowed = self._allowed(user, meta["owner"], identifier, op, permissions)
        oplog.log_permission(user, op, identifier, level, allowed)
        if not allowed:
            raise ProxyError("Permission denied.")
        return identifier, meta

    def _recover(self, identifier, meta):
        """Run recovery under the file lock when possible; otherwise read-only check."""
        try:
            with self._file_lock(identifier):
                return self.storage.recover(meta["owner"], identifier, meta["checksum"], repair=True)
        except ProxyError:
            return self.storage.recover(meta["owner"], identifier, meta["checksum"], repair=False)

    # ------------------------------------------------------------ session api

    def login(self, username, password, client_id):
        expected = self.users.get(username)
        if expected is None or expected != password:
            oplog.log(str(username), "LOGIN_FAILED", "-", "FAILED", f"client={client_id}")
            raise ProxyError("Invalid username or password.")
        session_id = self.sessions.add(username, client_id)
        oplog.log(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                  f"client={client_id} session={session_id}")
        return session_id

    def logout(self, session_id):
        username, client_id = self._session(session_id)
        self.sessions.mark_offline(session_id)
        oplog.log(username, "LOGOUT", "-", "SUCCESS", f"client={client_id}")
        return "Logged out successfully."

    # ------------------------------------------------------------- file api

    def create_file(self, session_id, name, permission):
        user, cid = self._session(session_id)
        with opqueue.queued(cid, user, "CREATE_FILE", name):
            self._validate_name(name)
            if permission not in PERMISSION_LEVELS:
                raise ProxyError("Invalid permission. Choose one of: full, writable, readonly, private.")
            identifier = f"{user}_{name}"
            with self._catalog_lock():
                files = self.catalog.load()
                if identifier in files:
                    raise ProxyError("File already exists.")
                written, failed = self.storage.write_replicas(user, identifier, b"")
                if not written:
                    raise ProxyError("No storage server is available.")
                files[identifier] = {
                    "owner": user,
                    "name": name,
                    "created": _now_text(),
                    "modified": _now_text(),
                    "size": 0,
                    "checksum": checksum(b""),
                    "replicas": written,
                }
                permissions = config_store.load_permissions()
                permissions[identifier] = permission
                config_store.save_permissions(permissions)
                self.catalog.save(files)
            oplog.log(user, "CREATE_FILE", identifier, "SUCCESS",
                      f"permission={permission} replicas={','.join(written)} "
                      f"unavailable={','.join(failed) or 'none'}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        user, cid = self._session(session_id)
        with opqueue.queued(cid, user, "READ_FILE", file_name):
            identifier, meta = self._locate(user, file_name, "READ")
            result = self._recover(identifier, meta)
            if result["status"] == "LOST":
                if os.path.exists(self._lock_path(identifier)):
                    raise ProxyError(BUSY_WRITE_MESSAGE)
                raise ProxyError("Data lost: no intact replica is available.")
            text = result["data"].decode("utf-8", errors="replace")
            oplog.log(user, "READ_FILE", identifier, "SUCCESS",
                      f"source={result['source']} replica_status={result['status']}")
            return text

    def write_file(self, session_id, file_name, content):
        user, cid = self._session(session_id)
        with opqueue.queued(cid, user, "WRITE_FILE", file_name):
            if not isinstance(content, str):
                raise ProxyError("Content must be text.")
            data = content.encode("utf-8")
            if len(data) > self.max_file_size:
                raise ProxyError(f"File exceeds the {self.max_file_size // 1024}KB size limit.")
            identifier, meta = self._locate(user, file_name, "WRITE")
            with self._file_lock(identifier):
                written, failed = self.storage.write_replicas(meta["owner"], identifier, data)
                if not written:
                    raise ProxyError("No storage server is available.")
                with self._catalog_lock():
                    files = self.catalog.load()
                    if identifier in files:
                        files[identifier].update(
                            size=len(data),
                            checksum=checksum(data),
                            replicas=written,
                            modified=_now_text(),
                        )
                    self.catalog.save(files)
            oplog.log(user, "WRITE_FILE", identifier, "SUCCESS",
                      f"size={len(data)} replicas={','.join(written)} "
                      f"unavailable={','.join(failed) or 'none'}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        user, cid = self._session(session_id)
        with opqueue.queued(cid, user, "DELETE_FILE", file_name):
            identifier, meta = self._locate(user, file_name, "DELETE")
            with self._file_lock(identifier, wait=self.timeout):
                with self._catalog_lock():
                    files = self.catalog.load()
                    files.pop(identifier, None)
                    self.catalog.save(files)
                    permissions = config_store.load_permissions()
                    permissions.pop(identifier, None)
                    config_store.save_permissions(permissions)
                self.storage.delete_replicas(meta["owner"], identifier)
            oplog.log(user, "DELETE_FILE", identifier, "SUCCESS", f"owner={meta['owner']}")
        return "File deleted successfully."

    def list_files(self, session_id, target=None):
        user, _ = self._session(session_id)
        target = target or user
        if target not in self.users:
            raise ProxyError(f"Unknown user: {target}")
        files = self.catalog.load()
        permissions = config_store.load_permissions()
        rows = []
        for identifier in sorted(files):
            meta = files[identifier]
            if meta.get("owner") != target:
                continue
            if not self._allowed(user, target, identifier, "READ", permissions):
                continue
            rows.append({
                "name": meta.get("name", identifier),
                "identifier": identifier,
                "owner": target,
                "permission": permissions.get(identifier, "private"),
                "size": meta.get("size", 0),
                "created": meta.get("created", "-"),
                "replicas": self.storage.replica_states(target, identifier, meta.get("checksum", "")),
            })
        oplog.log(user, "LIST_FILES", target, "SUCCESS", f"count={len(rows)}")
        return rows

    def search(self, session_id, keyword):
        user, _ = self._session(session_id)
        if not keyword:
            raise ProxyError("Usage: search <keyword>")
        kw = keyword.lower()
        files = self.catalog.load()
        permissions = config_store.load_permissions()
        locations = {}
        for server, _owner, identifier, _path in self.storage.scan():
            locations.setdefault(identifier, []).append(server)
        results = []
        for identifier in sorted(files):
            meta = files[identifier]
            name = meta.get("name", identifier)
            if kw not in name.lower():
                continue
            if not self._allowed(user, meta["owner"], identifier, "READ", permissions):
                continue
            results.append({
                "name": name,
                "identifier": identifier,
                "owner": meta["owner"],
                "permission": permissions.get(identifier, "private"),
                "locations": sorted(locations.get(identifier, [])),
            })
        oplog.log(user, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    # ------------------------------------------------------- system api

    def integrity(self):
        files = self.catalog.load()
        report = []
        for identifier in sorted(files):
            meta = files[identifier]
            result = self._recover(identifier, meta)
            report.append({
                "file": identifier,
                "owner": meta.get("owner"),
                "states": result["states"],
                "status": result["status"],
                "consistent": result["status"] in ("OK", "RECOVERED"),
                "repaired": result["repaired"],
            })
        consistent = sum(1 for item in report if item["consistent"])
        oplog.log("system", "INTEGRITY_CHECK", "all", "SUCCESS",
                  f"files={len(report)} consistent={consistent}")
        return report

    def status(self):
        clients = self.sessions.list_active()
        servers = {s: ("ONLINE" if self.storage.is_available(s) else "OFFLINE")
                   for s in self.servers}
        distribution = {s: 0 for s in self.servers}
        for server, _owner, _identifier, _path in self.storage.scan():
            distribution[server] = distribution.get(server, 0) + 1
        return {
            "clients": clients,
            "max_clients": self.system_config["max_clients"],
            "servers": servers,
            "distribution": distribution,
            "file_count": len(self.catalog.load()),
        }

    def config(self):
        return copy.deepcopy(self.system_config)

    def init_system(self):
        paths.ensure_layout()
        config_store.ensure_default_config()
        return "System initialized."

    def cleanup_system(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            paths.clear_directory(directory)
        paths.ensure_layout()
        return "System cleaned up. Configuration preserved."
