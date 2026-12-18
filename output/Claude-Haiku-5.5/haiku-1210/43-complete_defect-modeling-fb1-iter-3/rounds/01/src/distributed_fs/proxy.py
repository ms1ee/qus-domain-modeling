"""Proxy server: sessions, permission checks, replicated storage and logging."""
import os

from distributed_fs.common import (
    BUSY_FILE_MESSAGE,
    FSError,
    make_file_id,
    now_iso,
    sha256_hex,
    validate_file_name,
)
from distributed_fs.config import ensure_config_files, load_system_config, load_users
from distributed_fs.locks import locked
from distributed_fs.oplog import log_operation
from distributed_fs.opqueue import complete, enqueue
from distributed_fs.paths import ensure_directories
from distributed_fs.permissions import (
    PERMISSION_LEVELS,
    get_level,
    is_allowed,
    remove_level,
    set_level,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import (
    REPLICA_OK,
    REPLICA_RECOVERED,
    MetadataStore,
    StorageCluster,
)


class Proxy:
    def __init__(self):
        ensure_directories()
        ensure_config_files()
        self.system_config = load_system_config()
        self.operation_timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionManager(int(self.system_config["max_clients"]), self.operation_timeout)
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.metadata = MetadataStore(self.operation_timeout)

    # ------------------------------------------------------------------ helpers

    def _require_session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Please login first.")
        return session

    def _locate(self, username, file_name):
        """Resolve a file name to (owner, file_id, metadata): own file first, then others'."""
        entries = self.metadata.all()
        file_id = make_file_id(username, file_name)
        if file_id in entries:
            return username, file_id, entries[file_id]
        for owner in load_users():
            if owner == username:
                continue
            file_id = make_file_id(owner, file_name)
            if file_id in entries:
                return owner, file_id, entries[file_id]
        raise FSError("File not found.")

    def _check(self, session, owner, file_id, file_name, operation):
        level = get_level(file_id)
        is_owner = session["username"] == owner
        allowed = is_allowed(level, is_owner, operation)
        log_operation(session["username"], "PERMISSION_CHECK", file_id, level,
                      ("GRANTED" if allowed else "DENIED") + f" ({operation})")
        if not allowed:
            raise FSError("Permission denied.")

    def _file_lock(self, file_id):
        return locked(f"file_{file_id}", BUSY_FILE_MESSAGE, 0, self.operation_timeout)

    def _run_mutation(self, session, operation, file_id, level, action):
        ticket = enqueue(session["client_id"], operation, file_id)
        try:
            result = action()
        except FSError as exc:
            complete(ticket, f"FAILED: {exc.message}")
            log_operation(session["username"], operation, file_id, level, f"FAILED: {exc.message}")
            raise
        complete(ticket, "COMPLETED")
        log_operation(session["username"], operation, file_id, level, "SUCCESS")
        return result

    def _invalidate(self, file_name):
        """Remove stale copies of a file from every active client's cache."""
        for session in self.sessions.list_active():
            cache_dir = session.get("cache_dir")
            if not cache_dir:
                continue
            try:
                os.remove(os.path.join(cache_dir, file_name))
            except OSError:
                pass

    def _fetch(self, owner, file_name, entry, actor):
        file_id = make_file_id(owner, file_name)
        data, _states, repaired = self.storage.check(owner, file_name, entry.get("checksum"), repair=True)
        for server in repaired:
            log_operation(actor, "RECOVER_REPLICA", file_id, None, f"RECOVERED on {server}")
        if data is None:
            raise FSError("File data is unavailable: no intact replica found.")
        return data

    def _distribution(self, owner, name, checksum):
        _data, states, _repaired = self.storage.check(owner, name, checksum, repair=False)
        return states

    def _file_record(self, file_id, entry):
        owner = entry.get("owner", "")
        name = entry.get("name", "")
        return {
            "name": name,
            "owner": owner,
            "permission": get_level(file_id),
            "size": entry.get("size", 0),
            "distribution": self._distribution(owner, name, entry.get("checksum")),
        }

    # ------------------------------------------------------------ session API

    def login(self, username, password, client_id, cache_dir):
        if load_users().get(username) != password:
            log_operation(username, "LOGIN_FAILED", None, None, "FAILED: invalid username or password")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.create(username, client_id, cache_dir)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", None, None, f"FAILED: {exc.message}")
            raise
        log_operation(username, "LOGIN_SUCCESS", None, None, "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", None, None, "SUCCESS")
        return "Logged out."

    def check_permission(self, session_id, file_name, operation="read"):
        """Verify access before a file operation. Returns the owner username."""
        session = self._require_session(session_id)
        validate_file_name(file_name)
        owner, file_id, _entry = self._locate(session["username"], file_name)
        self._check(session, owner, file_id, file_name, operation)
        return owner

    # ------------------------------------------------------------- file API

    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        validate_file_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission. Choose one of: full, writable, readonly, private.")
        username = session["username"]
        file_id = make_file_id(username, file_name)

        def action():
            with self._file_lock(file_id):
                if self.metadata.get(file_id) is not None:
                    raise FSError("File already exists.")
                written = self.storage.write_replicas(username, file_name, b"")
                if not written:
                    raise FSError("No storage server is available.")
                stamp = now_iso()
                self.metadata.put(file_id, {
                    "owner": username,
                    "name": file_name,
                    "created": stamp,
                    "modified": stamp,
                    "size": 0,
                    "checksum": sha256_hex(b""),
                    "replicas": written,
                })
                set_level(file_id, permission)
            self._invalidate(file_name)
            return "File created successfully."

        return self._run_mutation(session, "CREATE_FILE", file_id, permission, action)

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        validate_file_name(file_name)
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        owner, file_id, entry = self._locate(session["username"], file_name)
        level = get_level(file_id)
        self._check(session, owner, file_id, file_name, "write")

        def action():
            with self._file_lock(file_id):
                written = self.storage.write_replicas(owner, file_name, data)
                if not written:
                    raise FSError("No storage server is available.")
                updated = dict(entry)
                updated.update({
                    "size": len(data),
                    "checksum": sha256_hex(data),
                    "modified": now_iso(),
                    "replicas": written,
                })
                self.metadata.put(file_id, updated)
            self._invalidate(file_name)
            return "File written successfully."

        return self._run_mutation(session, "WRITE_FILE", file_id, level, action)

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        validate_file_name(file_name)
        owner, file_id, entry = self._locate(session["username"], file_name)
        level = get_level(file_id)
        self._check(session, owner, file_id, file_name, "read")
        data = self._fetch(owner, file_name, entry, session["username"])
        log_operation(session["username"], "READ_FILE", file_id, level, "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        validate_file_name(file_name)
        owner, file_id, _entry = self._locate(session["username"], file_name)
        level = get_level(file_id)
        self._check(session, owner, file_id, file_name, "delete")

        def action():
            with self._file_lock(file_id):
                self.storage.remove_replicas(owner, file_name)
                self.metadata.remove(file_id)
                remove_level(file_id)
            self._invalidate(file_name)
            return "File deleted successfully."

        return self._run_mutation(session, "DELETE_FILE", file_id, level, action)

    def list_files(self, session_id, username=None):
        session = self._require_session(session_id)
        target = username or session["username"]
        if target not in load_users():
            raise FSError(f"Unknown user: {target}")
        entries = self.metadata.all()
        records = []
        for file_id in sorted(entries):
            entry = entries[file_id]
            if entry.get("owner") != target:
                continue
            records.append(self._file_record(file_id, entry))
        log_operation(session["username"], "LIST_FILES", target, None, f"SUCCESS ({len(records)} files)")
        return records

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        needle = keyword.lower()
        entries = self.metadata.all()
        results = []
        for file_id in sorted(entries):
            entry = entries[file_id]
            name = entry.get("name", "")
            if needle not in name.lower():
                continue
            owner = entry.get("owner", "")
            level = get_level(file_id)
            if not is_allowed(level, session["username"] == owner, "read"):
                continue
            distribution = self._distribution(owner, name, entry.get("checksum"))
            locations = [server for server, state in sorted(distribution.items()) if state == REPLICA_OK]
            results.append({"name": name, "owner": owner, "permission": level, "locations": locations})
        log_operation(session["username"], "SEARCH", keyword, None, f"SUCCESS ({len(results)} matches)")
        return results

    def integrity_check(self, session_id):
        session = self._require_session(session_id)
        entries = self.metadata.all()
        results = []
        for file_id in sorted(entries):
            entry = entries[file_id]
            owner = entry.get("owner", "")
            name = entry.get("name", "")
            good, states, repaired = self.storage.check(owner, name, entry.get("checksum"), repair=True)
            if good is None:
                status = "CORRUPTED (no intact replica)"
            elif repaired:
                status = "RECOVERED"
            elif all(state == REPLICA_OK for state in states.values()):
                status = "CONSISTENT"
            else:
                status = "DEGRADED"
            for server in repaired:
                log_operation(session["username"], "RECOVER_REPLICA", file_id, None, f"RECOVERED on {server}")
            healthy = [server for server, state in states.items()
                       if state in (REPLICA_OK, REPLICA_RECOVERED)]
            if good is not None and sorted(healthy) != sorted(entry.get("replicas", [])):
                updated = dict(entry)
                updated["replicas"] = healthy
                self.metadata.put(file_id, updated)
            results.append({"name": name, "owner": owner, "status": status, "distribution": states})
        log_operation(session["username"], "INTEGRITY_CHECK", None, None, f"SUCCESS ({len(results)} files)")
        return results

    def status(self, session_id):
        self._require_session(session_id)
        servers = {
            name: ("HEALTHY" if self.storage.is_healthy(name) else "UNAVAILABLE")
            for name in self.storage.server_names
        }
        entries = self.metadata.all()
        files = [self._file_record(file_id, entries[file_id]) for file_id in sorted(entries)]
        return {
            "max_clients": self.sessions.max_clients,
            "clients": self.sessions.list_active(),
            "servers": servers,
            "files": files,
        }

    def get_config(self):
        return {
            "storage_server_count": len(self.storage.server_names),
            "max_clients": self.sessions.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.operation_timeout,
        }
