"""Proxy server: the single entry point through which clients reach storage."""
import os
import re
import shutil
import time

from distributed_fs import config
from distributed_fs.errors import FSError
from distributed_fs.locking import complete_operation, enqueue_operation, file_lock
from distributed_fs.logger import log_operation
from distributed_fs.permissions import (
    check_access,
    get_level,
    is_allowed,
    load_permissions,
)
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager, sha256_bytes

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
BUSY_WRITE = "File is being written by another process, please retry later."
BUSY_META = "System metadata is busy, please retry later."
METADATA_WAIT = 5.0


def _clear_dir(path):
    if not os.path.isdir(path):
        return
    for name in os.listdir(path):
        full = os.path.join(path, name)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass


class Proxy:
    """Coordinates sessions, permissions, locking, replication and logging."""

    def __init__(self):
        config.ensure_defaults()
        self.system_config = config.load_system_config()
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config)
        self.storage.ensure_servers()

    # ------------------------------------------------------------ helpers
    def _index(self):
        data = config.read_json(config.INDEX_FILE, {})
        return data if isinstance(data, dict) else {}

    def _entry(self, file_id):
        entry = self._index().get(file_id)
        if entry is None:
            raise FSError("File not found.")
        return entry

    def _session(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            raise FSError("Please login first.")
        return record["username"], record["client_id"]

    @staticmethod
    def _validate_name(name):
        if not isinstance(name, str) or not NAME_PATTERN.match(name):
            raise FSError("Invalid file name.")

    def _resolve(self, user, name):
        """Own file first, otherwise another user's file with the same name."""
        index = self._index()
        own = f"{user}_{name}"
        if own in index:
            return own
        for fid in sorted(index):
            if index[fid].get("name") == name:
                return fid
        raise FSError("File not found.")

    def _check(self, user, file_id, entry, op):
        level = get_level(load_permissions(), file_id)
        if not check_access(user, file_id, entry["owner"], level, op):
            raise FSError("Permission denied.")

    def _states(self, file_id, entry):
        return self.storage.replica_states(entry["owner"], file_id, entry["checksum"])

    def _recover(self, file_id, entry):
        recovered = self.storage.recover(entry["owner"], file_id, entry["checksum"])
        if recovered:
            log_operation("system", "RECOVER_REPLICA", file_id, "SUCCESS",
                          f"restored={','.join(recovered)}")
        return recovered

    def _heal(self, file_id, entry):
        """Repair replicas during a read; skipped silently when a writer holds the file."""
        states = self._states(file_id, entry)
        if all(v == "OK" for v in states.values()):
            return []
        try:
            with file_lock(file_id, "system", wait=0.0, busy_message=BUSY_WRITE):
                return self._recover(file_id, entry)
        except FSError:
            return []

    def _update_metadata(self, mutate):
        """Read-modify-write the index and permission tables under the metadata lock."""
        with file_lock("metadata", "proxy", wait=METADATA_WAIT, busy_message=BUSY_META):
            index = self._index()
            perms = load_permissions()
            result = mutate(index, perms)
            config.write_json(config.INDEX_FILE, index)
            config.write_json(config.PERMISSIONS_FILE, perms)
            return result

    def _run(self, session_id, op, target, fn):
        """Run a file operation with an operation queue record and failure logging."""
        user, client_id = self._session(session_id)
        queue = enqueue_operation(client_id, op, target, user)
        try:
            result = fn(user)
        except (FSError, OSError) as exc:
            message = str(exc) if isinstance(exc, FSError) else f"Storage error: {exc}"
            log_operation(user, op, target, "FAILED", message)
            complete_operation(queue, "failed")
            if isinstance(exc, FSError):
                raise
            raise FSError(message) from exc
        complete_operation(queue, "completed")
        return result

    # ------------------------------------------------------------ sessions
    def login(self, client_id, username, password):
        users = config.read_json(config.USERS_FILE, {})
        if not isinstance(users, dict) or username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", None, "FAILED", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = self.sessions.login(client_id, username)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", None, "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", None, "SUCCESS",
                      f"session={session_id} client={client_id}")
        return session_id

    def logout(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            raise FSError("Please login first.")
        self.sessions.logout(session_id)
        log_operation(record["username"], "LOGOUT", None, "SUCCESS",
                      f"client={record['client_id']}")

    # ------------------------------------------------------------ file operations
    def create_file(self, session_id, file_name, permission="private"):
        self._validate_name(file_name)
        if permission not in config.PERMISSION_LEVELS:
            raise FSError("Invalid permission. Use full, writable, readonly or private.")

        def fn(user):
            fid = f"{user}_{file_name}"
            with file_lock(fid, user, wait=0.0, busy_message=BUSY_WRITE):
                if fid in self._index():
                    raise FSError("File already exists.")
                self.storage.ensure_servers()
                data = b""
                self.storage.write_replicas(user, fid, data)
                now = time.time()
                entry = {
                    "owner": user,
                    "name": file_name,
                    "size": 0,
                    "checksum": sha256_bytes(data),
                    "created": now,
                    "modified": now,
                    "replicas": list(self.storage.servers),
                }

                def mutate(index, perms):
                    index[fid] = entry
                    perms[fid] = permission

                self._update_metadata(mutate)
            log_operation(user, "CREATE_FILE", fid, "SUCCESS", f"permission={permission}")
            return fid

        return self._run(session_id, "CREATE_FILE", file_name, fn)

    def read_file(self, session_id, file_name):
        def fn(user):
            fid = self._resolve(user, file_name)
            entry = self._entry(fid)
            self._check(user, fid, entry, "read")
            self._heal(fid, entry)
            data = self.storage.read_valid(entry["owner"], fid, entry["checksum"])
            if data is None:
                raise FSError("File data is unavailable on all storage servers.")
            log_operation(user, "READ_FILE", fid, "SUCCESS", f"size={len(data)}")
            return data.decode("utf-8", errors="replace")

        return self._run(session_id, "READ_FILE", file_name, fn)

    def check_read(self, session_id, file_name):
        """Verify that the caller may read file_name (used to validate cache hits)."""
        user, _client_id = self._session(session_id)
        try:
            fid = self._resolve(user, file_name)
            entry = self._entry(fid)
            self._check(user, fid, entry, "read")
        except FSError as exc:
            log_operation(user, "READ_FILE", file_name, "FAILED", f"cache validation: {exc}")
            raise
        return fid

    def write_file(self, session_id, file_name, content):
        data = content.encode("utf-8")
        if len(data) > int(self.system_config.get("max_file_size", 500 * 1024)):
            raise FSError("File exceeds the maximum size of 500KB.")

        def fn(user):
            fid = self._resolve(user, file_name)
            entry = self._entry(fid)
            self._check(user, fid, entry, "write")
            with file_lock(fid, user, wait=0.0, busy_message=BUSY_WRITE):
                self._recover(fid, entry)
                self.storage.write_replicas(entry["owner"], fid, data)
                checksum = sha256_bytes(data)

                def mutate(index, perms):
                    record = index.get(fid)
                    if record is None:
                        raise FSError("File not found.")
                    record.update(size=len(data), checksum=checksum,
                                  modified=time.time(),
                                  replicas=list(self.storage.servers))

                self._update_metadata(mutate)
            log_operation(user, "WRITE_FILE", fid, "SUCCESS", f"size={len(data)}")
            return None

        return self._run(session_id, "WRITE_FILE", file_name, fn)

    def delete_file(self, session_id, file_name):
        def fn(user):
            fid = self._resolve(user, file_name)
            entry = self._entry(fid)
            self._check(user, fid, entry, "delete")
            with file_lock(fid, user, wait=0.0, busy_message=BUSY_WRITE):
                self.storage.delete_replicas(entry["owner"], fid)

                def mutate(index, perms):
                    index.pop(fid, None)
                    perms.pop(fid, None)

                self._update_metadata(mutate)
            log_operation(user, "DELETE_FILE", fid, "SUCCESS")
            return None

        return self._run(session_id, "DELETE_FILE", file_name, fn)

    def search(self, session_id, keyword):
        def fn(user):
            perms = load_permissions()
            results = []
            for fid, entry in sorted(self._index().items()):
                if keyword.lower() not in str(entry.get("name", "")).lower():
                    continue
                level = get_level(perms, fid)
                if not is_allowed(user, entry["owner"], level, "read"):
                    continue
                results.append({
                    "file_id": fid,
                    "name": entry.get("name"),
                    "owner": entry["owner"],
                    "replicas": self._states(fid, entry),
                })
            log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
            return results

        return self._run(session_id, "SEARCH_FILE", keyword, fn)

    def list_files(self, session_id, owner=None):
        def fn(user):
            target = owner or user
            perms = load_permissions()
            rows = []
            for fid, entry in sorted(self._index().items()):
                if entry.get("owner") != target:
                    continue
                level = get_level(perms, fid)
                if not is_allowed(user, target, level, "read"):
                    continue
                rows.append({
                    "file_id": fid,
                    "name": entry.get("name"),
                    "owner": target,
                    "permission": level,
                    "size": entry.get("size", 0),
                    "replicas": self._states(fid, entry),
                })
            log_operation(user, "LIST_FILES", target, "SUCCESS", f"count={len(rows)}")
            return rows

        return self._run(session_id, "LIST_FILES", owner or "*", fn)

    # ------------------------------------------------------------ system operations
    def integrity_check(self):
        """Verify existence and content of every replica and repair when possible."""
        results = []
        for fid, entry in sorted(self._index().items()):
            before = self._states(fid, entry)
            recovered = []
            status = None
            if all(v == "OK" for v in before.values()):
                status = None
            else:
                try:
                    with file_lock(fid, "integrity", wait=0.0, busy_message=BUSY_WRITE):
                        recovered = self._recover(fid, entry)
                except FSError:
                    status = "IN_USE"
            after = self._states(fid, entry)
            if status is None:
                if all(v == "OK" for v in after.values()):
                    status = "RECOVERED" if recovered else "CONSISTENT"
                elif any(v == "OK" for v in after.values()):
                    status = "DEGRADED"
                else:
                    status = "LOST"
            results.append({
                "file_id": fid,
                "owner": entry.get("owner"),
                "status": status,
                "replicas": after,
                "recovered": recovered,
            })
        log_operation("system", "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(results)}")
        return results

    def system_status(self):
        distribution = []
        counts = {s: 0 for s in self.storage.servers}
        for fid, entry in sorted(self._index().items()):
            states = self._states(fid, entry)
            for server, state in states.items():
                if state == "OK":
                    counts[server] += 1
            distribution.append({"file_id": fid, "owner": entry.get("owner"),
                                 "replicas": states})
        server_status = self.storage.server_status()
        servers = {s: {"status": server_status[s], "files": counts[s]}
                   for s in self.storage.servers}
        return {
            "active_clients": self.sessions.active_sessions(),
            "max_clients": self.sessions.max_clients,
            "servers": servers,
            "distribution": distribution,
        }

    def init_system(self):
        config.ensure_defaults()
        self.storage.ensure_servers()
        log_operation("system", "INIT_SYSTEM", None, "SUCCESS")

    def cleanup_system(self):
        """Delete user data (servers/, clients/, logs/ contents); keep config/."""
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            _clear_dir(directory)
        config.ensure_dirs()
        self.storage.ensure_servers()
