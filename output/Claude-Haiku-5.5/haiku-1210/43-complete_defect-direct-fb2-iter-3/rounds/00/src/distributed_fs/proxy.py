"""Proxy server: authentication, sessions, permission checks, queueing and storage access."""

import os
import re
import shutil
import time

from distributed_fs import settings
from distributed_fs.errors import (
    AuthError,
    FileAlreadyExists,
    FileBusyError,
    FileNotFound,
    FileTooLarge,
    FSError,
    InvalidArgument,
    StorageError,
)
from distributed_fs.locks import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.op_queue import OperationQueue
from distributed_fs.permissions import OP_DELETE, OP_READ, OP_WRITE, enforce, is_allowed
from distributed_fs.session import SessionManager
from distributed_fs.storage import (
    STATUS_OK,
    StorageManager,
    checksum,
    make_identifier,
)

NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def validate_name(file_name):
    if (
        not isinstance(file_name, str)
        or NAME_PATTERN.fullmatch(file_name) is None
        or ".." in file_name
    ):
        raise InvalidArgument("Invalid file name. Use letters, digits, '.', '_' or '-'.")
    return file_name


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _clear_directory(directory):
    os.makedirs(directory, exist_ok=True)
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
        except OSError:
            continue


class Proxy:
    def __init__(self):
        settings.ensure_dirs()
        self.system_config = settings.load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.sessions = SessionManager(int(self.system_config["max_clients"]), self.timeout)
        self.storage = StorageManager(self.system_config, self.timeout)
        self.queue = OperationQueue()

    # ----- internal helpers ---------------------------------------------
    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise AuthError("Please login first.")
        return session

    def _write_lock(self, resource):
        lock = FileLock(resource, self.timeout)
        if not lock.acquire(wait=0.0):
            raise FileBusyError()
        return lock

    def _run(self, session, operation, target, action):
        """Run an operation through the operation queue and record its outcome."""
        user = session["username"]
        path = self.queue.enqueue(session["client_id"], user, operation, target)
        try:
            result = action()
        except Exception as exc:
            message = str(exc) if isinstance(exc, FSError) else f"Internal error: {exc}"
            self.queue.mark(path, "failed", message)
            log_operation(user, operation, target, "FAILED", message)
            raise
        self.queue.mark(path, "done", "")
        log_operation(user, operation, target, "SUCCESS", f"client={session['client_id']}")
        return result

    def _find(self, user, file_name):
        """Resolve a name to the current user's file first, then to another owner's file."""
        ident = make_identifier(user, file_name)
        entries = self.storage.all_entries()
        if ident in entries:
            return entries[ident]
        for key in sorted(entries):
            if entries[key].get("name") == file_name:
                return entries[key]
        raise FileNotFound()

    def _read_content(self, entry):
        inspection = self.storage.inspect(entry)
        data = next((d for status, d in inspection.values() if status == STATUS_OK), None)
        if data is None:
            raise StorageError("No valid replica is available for this file.")
        if any(status != STATUS_OK for status, _ in inspection.values()):
            recovered = self.storage.recover(entry, inspection)
            if recovered:
                log_operation(
                    "system",
                    "RECOVER_REPLICA",
                    entry["identifier"],
                    "SUCCESS",
                    f"servers={','.join(recovered)}",
                )
        return data.decode("utf-8", errors="replace")

    # ----- authentication -----------------------------------------------
    def login(self, username, password):
        users = settings.load_users()
        if username not in users or users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", "invalid credentials")
            raise AuthError()
        session = self.sessions.create(username, os.getpid())
        log_operation(
            username,
            "LOGIN_SUCCESS",
            f"client{session['client_id']}",
            "SUCCESS",
            f"session={session['session_id']}",
        )
        return session

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.end(session_id)
        log_operation(session["username"], "LOGOUT", f"client{session['client_id']}", "SUCCESS")

    # ----- file operations ----------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)
        if permission not in settings.PERMISSION_LEVELS:
            raise InvalidArgument("Invalid permission level. Use full, writable, readonly or private.")
        ident = make_identifier(user, file_name)

        def action():
            lock = self._write_lock(ident)
            try:
                if self.storage.get_entry(ident) is not None:
                    raise FileAlreadyExists()
                replicas = self.storage.write_replicas(user, ident, b"")
                now = _now()
                entry = {
                    "identifier": ident,
                    "owner": user,
                    "name": file_name,
                    "permission": permission,
                    "size": 0,
                    "created": now,
                    "modified": now,
                    "checksum": checksum(b""),
                    "replicas": replicas,
                }
                self.storage.set_entry(ident, entry)
            finally:
                lock.release()
            return ident

        return self._run(session, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)

        def action():
            entry = self._find(user, file_name)
            enforce(user, entry["owner"], entry["permission"], OP_READ, file_name)
            return self._read_content(entry)

        return self._run(session, "READ_FILE", file_name, action)

    def check_access(self, session_id, file_name):
        """Verify read access for a cached file. Raises on denial or if the file is gone."""
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)
        entry = self._find(user, file_name)
        enforce(user, entry["owner"], entry["permission"], OP_READ, file_name)
        return True

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)
        if not isinstance(content, str):
            content = str(content)
        data = content.encode("utf-8")

        def action():
            entry = self._find(user, file_name)
            enforce(user, entry["owner"], entry["permission"], OP_WRITE, file_name)
            if len(data) > self.max_file_size:
                raise FileTooLarge()
            ident = entry["identifier"]
            lock = self._write_lock(ident)
            try:
                replicas = self.storage.write_replicas(entry["owner"], ident, data)
                updated = dict(entry)
                updated.update(
                    size=len(data),
                    modified=_now(),
                    checksum=checksum(data),
                    replicas=replicas,
                )
                self.storage.set_entry(ident, updated)
            finally:
                lock.release()
            return None

        return self._run(session, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_name(file_name)

        def action():
            entry = self._find(user, file_name)
            enforce(user, entry["owner"], entry["permission"], OP_DELETE, file_name)
            ident = entry["identifier"]
            lock = self._write_lock(ident)
            try:
                self.storage.delete_replicas(entry)
                self.storage.remove_entry(ident)
            finally:
                lock.release()
            return None

        return self._run(session, "DELETE_FILE", file_name, action)

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        keyword = str(keyword)

        def action():
            results = []
            entries = self.storage.all_entries()
            for key in sorted(entries):
                entry = entries[key]
                if keyword.lower() not in entry.get("name", "").lower():
                    continue
                results.append(
                    {
                        "identifier": entry["identifier"],
                        "owner": entry["owner"],
                        "name": entry["name"],
                        "permission": entry["permission"],
                        "accessible": is_allowed(user, entry["owner"], entry["permission"], OP_READ),
                        "servers": self.storage.locate(entry),
                    }
                )
            return results

        return self._run(session, "SEARCH_FILE", keyword, action)

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        owner = owner or user

        def action():
            items = []
            entries = self.storage.all_entries()
            for key in sorted(entries):
                entry = entries[key]
                if entry["owner"] != owner:
                    continue
                if not is_allowed(user, owner, entry["permission"], OP_READ):
                    continue
                items.append(
                    {
                        "name": entry["name"],
                        "owner": owner,
                        "permission": entry["permission"],
                        "size": entry.get("size", 0),
                        "modified": entry.get("modified", "-"),
                        "distribution": self.storage.statuses(entry),
                    }
                )
            return items

        return self._run(session, "LIST_FILES", owner, action)

    # ----- system operations --------------------------------------------
    def integrity_check(self):
        report = []
        for ident, entry in sorted(self.storage.all_entries().items()):
            inspection = self.storage.inspect(entry)
            statuses = {server: status for server, (status, _) in inspection.items()}
            consistent = all(status == STATUS_OK for status in statuses.values())
            recovered = []
            unrecoverable = False
            if not consistent:
                try:
                    recovered = self.storage.recover(entry, inspection)
                except StorageError:
                    unrecoverable = True
            report.append(
                {
                    "identifier": ident,
                    "name": entry.get("name"),
                    "owner": entry.get("owner"),
                    "statuses": statuses,
                    "consistent": consistent,
                    "recovered": recovered,
                    "unrecoverable": unrecoverable,
                }
            )
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}")
        return report

    def status(self):
        entries = self.storage.all_entries()
        distribution = {server: 0 for server in self.storage.server_names}
        for entry in entries.values():
            for server in self.storage.locate(entry):
                distribution[server] += 1
        return {
            "active_clients": self.sessions.active(),
            "max_clients": self.sessions.max_clients,
            "servers": {
                server: ("ONLINE" if self.storage.is_available(server) else "OFFLINE")
                for server in self.storage.server_names
            },
            "distribution": distribution,
            "file_count": len(entries),
        }

    def config(self):
        return dict(self.system_config)

    def init_system(self):
        settings.ensure_dirs()
        log_operation("system", "INIT_SYSTEM", "-", "SUCCESS")

    def cleanup_system(self):
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
            _clear_directory(directory)
        settings.ensure_dirs()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
