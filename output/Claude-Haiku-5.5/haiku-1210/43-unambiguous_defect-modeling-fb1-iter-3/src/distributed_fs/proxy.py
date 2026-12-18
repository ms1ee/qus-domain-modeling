"""Proxy server: authentication, permission checks, operation queue and
dispatch to the storage servers."""
import os
import shutil
from contextlib import contextmanager

from distributed_fs import config_store, op_queue, paths, permissions, sessions, storage
from distributed_fs.errors import FileBusy, FSError, PermissionDenied
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation

MAX_NAME_LENGTH = 255
DEFAULT_MAX_FILE_BYTES = 512 * 1024


def _validate_name(file_name):
    if (not file_name or file_name in (".", "..")
            or len(file_name) > MAX_NAME_LENGTH
            or "/" in file_name or "\\" in file_name
            or file_name.endswith(storage.META_SUFFIX)
            or file_name.endswith(".tmp")):
        raise FSError("Invalid file name.")


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for entry in os.listdir(directory):
        path = os.path.join(directory, entry)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass


class Proxy:
    """Central coordinator used by every client process."""

    def __init__(self):
        self.system_config = {}
        self.initialize()

    def initialize(self):
        """Create the directory structure and default configuration."""
        paths.ensure_dirs()
        config_store.ensure_default_config()
        self.system_config = config_store.load_system_config()

    # ----------------------------------------------------------- helpers
    def _session(self, session_id):
        return sessions.get(session_id)

    def _check(self, username, owner, identifier, action):
        """Verify permission, recording the verification in the log."""
        level = permissions.get_level(identifier)
        allowed = permissions.is_allowed(username, owner, level, action)
        verdict = "GRANTED" if allowed else "DENIED"
        log_operation(username, "PERMISSION_CHECK", identifier,
                      f"{action.upper()} {verdict}", level, verdict)
        if not allowed:
            raise PermissionDenied()

    @contextmanager
    def _operation(self, record, operation_type, target, use_lock):
        """Queue the operation, optionally lock the target, and log the outcome."""
        queue_path = op_queue.create_entry(record["client_id"], operation_type, target)
        lock = FileLock(target) if use_lock else None
        try:
            if lock is not None and not lock.acquire(wait=0):
                raise FileBusy()
            yield
        except BaseException as exc:
            op_queue.complete_entry(queue_path, "failed", str(exc))
            log_operation(record["username"], operation_type, target, f"FAILED: {exc}")
            raise
        else:
            op_queue.complete_entry(queue_path, "completed", "OK")
            log_operation(record["username"], operation_type, target, "SUCCESS")
        finally:
            if lock is not None:
                lock.release()

    # ------------------------------------------------------ session ops
    def login(self, username, password):
        users = config_store.load_users()
        if username not in users or users[username] != password:
            log_operation(username or "-", "LOGIN_FAILED", "-", "FAILED: invalid credentials")
            raise FSError("Invalid username or password.")
        max_clients = int(self.system_config.get("max_clients", 3))
        session_id, client_id = sessions.register(username, max_clients)
        log_operation(username, "LOGIN_SUCCESS", "-", f"SUCCESS: {client_id}")
        return session_id, client_id

    def logout(self, session_id):
        record = self._session(session_id)
        sessions.remove(session_id)
        log_operation(record["username"], "LOGOUT", "-", "SUCCESS")
        return record

    # ------------------------------------------------------- file ops
    def authorize(self, session_id, file_name, action):
        """Check that the session user may perform action on file_name."""
        record = self._session(session_id)
        user = record["username"]
        resolved = storage.resolve(file_name, user)
        if resolved is None:
            raise FSError("File not found.")
        owner, ident = resolved
        self._check(user, owner, ident, action)

    def create_file(self, session_id, file_name, permission="private"):
        record = self._session(session_id)
        user = record["username"]
        _validate_name(file_name)
        permission = (permission or "").lower()
        ident = storage.identifier(user, file_name)
        with self._operation(record, "CREATE_FILE", ident, use_lock=True):
            if permission not in permissions.LEVELS:
                raise FSError("Invalid permission. Use full, writable, readonly or private.")
            if storage.read_meta(user, ident) is not None:
                raise FSError("File already exists.")
            storage.write_replicas(user, file_name, b"", permission, version=1)
            permissions.set_level(ident, permission)

    def read_file(self, session_id, file_name):
        """Return the text content of a file (replicas verified and recovered)."""
        record = self._session(session_id)
        user = record["username"]
        resolved = storage.resolve(file_name, user)
        if resolved is None:
            raise FSError("File not found.")
        owner, ident = resolved
        with self._operation(record, "READ_FILE", ident, use_lock=False):
            self._check(user, owner, ident, "read")
            meta = storage.read_meta(owner, ident)
            if meta is None:
                raise FSError("File not found.")
            data, recovered = storage.recover(owner, ident, meta)
            if data is None:
                raise FSError("File data is unavailable: no valid replica found.")
            if recovered:
                log_operation(user, "RECOVERY", ident,
                              f"SUCCESS: restored {', '.join(recovered)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        user = record["username"]
        _validate_name(file_name)
        data = content.encode("utf-8")
        limit = int(self.system_config.get("max_file_size", DEFAULT_MAX_FILE_BYTES))
        if len(data) > limit:
            raise FSError("File exceeds the 500KB size limit.")
        resolved = storage.resolve(file_name, user)
        if resolved is None:
            raise FSError("File not found. Create it first with: create <filename> <permission>")
        owner, ident = resolved
        with self._operation(record, "WRITE_FILE", ident, use_lock=True):
            self._check(user, owner, ident, "write")
            meta = storage.read_meta(owner, ident)
            if meta is None:
                raise FSError("File not found.")
            level = permissions.get_level(ident)
            storage.write_replicas(owner, file_name, data, level,
                                   version=int(meta.get("version", 0)) + 1,
                                   created_at=meta.get("created_at"))

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        user = record["username"]
        resolved = storage.resolve(file_name, user)
        if resolved is None:
            raise FSError("File not found.")
        owner, ident = resolved
        with self._operation(record, "DELETE_FILE", ident, use_lock=True):
            self._check(user, owner, ident, "delete")
            storage.delete_replicas(owner, ident)
            permissions.remove_level(ident)

    def search(self, session_id, keyword):
        """Search storage servers for visible files whose name contains keyword."""
        record = self._session(session_id)
        user = record["username"]
        needle = keyword.lower()
        results = []
        for owner, ident, meta in storage.all_files():
            name = meta.get("name", ident)
            if needle not in name.lower():
                continue
            level = permissions.get_level(ident)
            if not permissions.is_allowed(user, owner, level, "read"):
                continue
            results.append({
                "name": name,
                "owner": owner,
                "identifier": ident,
                "locations": storage.distribution(owner, ident),
            })
        log_operation(user, "SEARCH", keyword, f"SUCCESS: {len(results)} matches")
        return results

    def list_files(self, session_id, owner=None):
        record = self._session(session_id)
        user = record["username"]
        entries = []
        for file_owner, ident, meta in storage.all_files():
            if owner and file_owner != owner:
                continue
            level = permissions.get_level(ident)
            if not permissions.is_allowed(user, file_owner, level, "read"):
                continue
            entries.append({
                "owner": file_owner,
                "name": meta.get("name", ident),
                "identifier": ident,
                "permission": level,
                "size": meta.get("size", 0),
                "locations": storage.distribution(file_owner, ident),
            })
        log_operation(user, "LIST_FILES", owner or "*", f"SUCCESS: {len(entries)} files")
        return entries

    # ------------------------------------------------- system ops
    def integrity(self, session_id=None):
        """Verify every replica of every file and repair damaged copies."""
        user = self._session(session_id)["username"] if session_id else "system"
        reports = []
        for owner, ident, meta in storage.all_files():
            states = storage.replica_states(owner, ident, meta)
            recovered = []
            if all(value == "ok" for value in states.values()):
                status = "CONSISTENT"
            else:
                data, recovered = storage.recover(owner, ident, meta)
                status = "RECOVERED" if data is not None else "UNRECOVERABLE"
                if recovered:
                    log_operation(user, "RECOVERY", ident,
                                  f"SUCCESS: restored {', '.join(recovered)}")
            reports.append({
                "identifier": ident,
                "owner": owner,
                "name": meta.get("name", ident),
                "states": states,
                "status": status,
            })
        log_operation(user, "INTEGRITY_CHECK", "-", f"SUCCESS: checked {len(reports)} files")
        return reports

    def status(self):
        files = []
        for owner, ident, meta in storage.all_files():
            files.append({
                "identifier": ident,
                "owner": owner,
                "name": meta.get("name", ident),
                "locations": storage.distribution(owner, ident),
            })
        return {
            "active_clients": sessions.list_active(),
            "servers": storage.server_status(),
            "files": files,
        }

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/) and keep config/."""
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(directory)
        paths.ensure_dirs()
        permissions.clear_all()
        log_operation("system", "CLEANUP", "-", "SUCCESS")
