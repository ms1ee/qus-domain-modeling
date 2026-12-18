"""Proxy server: authentication, permission checks, locking, and storage access."""
import os
import shutil
import time
from datetime import datetime

from distributed_fs import auth, logger, permissions, settings
from distributed_fs.exceptions import (
    AuthError,
    FileBusyError,
    FileMissingError,
    FSError,
    PermissionDenied,
    ValidationError,
)
from distributed_fs.filelock import FileLock
from distributed_fs.operation_queue import OperationQueue
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import StorageCluster

INVALID_NAME_CHARS = set('/\\:*?"<>|')
MAX_NAME_LENGTH = 200


def validate_file_name(file_name):
    if not isinstance(file_name, str) or not file_name.strip():
        raise ValidationError("Invalid file name.")
    if file_name != file_name.strip() or file_name.startswith("."):
        raise ValidationError("Invalid file name.")
    if len(file_name) > MAX_NAME_LENGTH:
        raise ValidationError("Invalid file name.")
    if any(ch in INVALID_NAME_CHARS or ord(ch) < 32 for ch in file_name):
        raise ValidationError("Invalid file name.")
    return file_name


def _clear_directory(directory):
    os.makedirs(directory, exist_ok=True)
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
    def __init__(self):
        settings.initialize_system()
        self.system_config = settings.load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.storage = StorageCluster()
        self.sessions = SessionStore(self.system_config["max_clients"], self.timeout)
        self.queue = OperationQueue()

    # ----- session handling -------------------------------------------------
    def login(self, username, password, client_id=None):
        username = (username or "").strip()
        client_id = client_id or f"client_{os.getpid()}"
        if not auth.authenticate(username, password):
            logger.record(username or "-", "LOGIN_FAILED", "-", "-", "FAILED")
            raise AuthError("Login failed: invalid username or password.")
        session = self.sessions.create(username, client_id)
        logger.record(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        logger.record(session.username, "LOGOUT", "-", "-", "SUCCESS")

    def _session(self, session_id):
        if not session_id:
            raise AuthError("Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise AuthError("Please login first.")
        return session

    # ----- helpers ----------------------------------------------------------
    def _write_lock(self, identifier):
        return FileLock(f"file_{identifier}", self.timeout)

    def _run(self, session, operation, target, action):
        request_path = self.queue.enqueue(session.client_id, operation, session.username, target)
        try:
            result = action()
        except FSError as exc:
            self.queue.complete(request_path, exc.status_code, str(exc))
            logger.record(session.username, operation, target, "-", f"FAILED: {exc}")
            raise
        self.queue.complete(request_path, 200, "OK")
        return result

    def _resolve(self, session, file_name, operation):
        """Find the file (own first, then other users') and check permission."""
        validate_file_name(file_name)
        owners = []
        if self.storage.has_replica(session.username, file_name):
            owners.append(session.username)
        for owner in self.storage.find_owners(file_name):
            if owner not in owners:
                owners.append(owner)
        if not owners:
            raise FileMissingError("File not found.")
        for owner in owners:
            identifier = f"{owner}_{file_name}"
            if permissions.check_access(session.username, owner, identifier, operation):
                return owner, identifier
        raise PermissionDenied("Permission denied.")

    # ----- file operations --------------------------------------------------
    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        validate_file_name(file_name)
        permissions.validate_level(permission)

        def action():
            identifier = f"{session.username}_{file_name}"
            with self._write_lock(identifier):
                if self.storage.has_replica(session.username, file_name):
                    raise ValidationError("File already exists.")
                self.storage.write_replicas(session.username, file_name, "")
                permissions.set_level(identifier, permission)
            logger.record(session.username, "CREATE_FILE", identifier, permission, "SUCCESS")
            return identifier

        return self._run(session, "CREATE_FILE", file_name, action)

    def read_file(self, session_id, file_name):
        session = self._session(session_id)

        def action():
            owner, identifier = self._resolve(session, file_name, "read")
            content = self.storage.read_content(owner, file_name)
            level = permissions.get_level(identifier) or "private"
            logger.record(session.username, "READ_FILE", identifier, level, "SUCCESS")
            return content

        return self._run(session, "READ_FILE", file_name, action)

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        validate_file_name(file_name)
        if not isinstance(content, str):
            raise ValidationError("Content must be text.")
        if len(content.encode("utf-8")) > settings.MAX_FILE_SIZE_BYTES:
            raise ValidationError("File exceeds the 500KB limit.")

        def action():
            owner, identifier = self._resolve(session, file_name, "write")
            with self._write_lock(identifier):
                if not self.storage.has_replica(owner, file_name):
                    raise FileMissingError("File not found.")
                self.storage.write_replicas(owner, file_name, content)
            level = permissions.get_level(identifier) or "private"
            logger.record(session.username, "WRITE_FILE", identifier, level, "SUCCESS")
            return identifier

        return self._run(session, "WRITE_FILE", file_name, action)

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)

        def action():
            owner, identifier = self._resolve(session, file_name, "delete")
            level = permissions.get_level(identifier) or "private"
            with self._write_lock(identifier):
                self.storage.delete_replicas(owner, file_name)
                permissions.remove_level(identifier)
            logger.record(session.username, "DELETE_FILE", identifier, level, "SUCCESS")
            return identifier

        return self._run(session, "DELETE_FILE", file_name, action)

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        if not keyword or not keyword.strip():
            raise ValidationError("Search keyword is required.")

        def action():
            needle = keyword.lower()
            matches = []
            for (owner, name), placements in sorted(self.storage.list_files().items()):
                if needle not in name.lower():
                    continue
                identifier = f"{owner}_{name}"
                level = permissions.get_level(identifier) or "private"
                matches.append(
                    {
                        "owner": owner,
                        "file_name": name,
                        "permission": level,
                        "locations": sorted(placements),
                        "readable": permissions.is_allowed(
                            session.username, owner, level, "read"
                        ),
                    }
                )
            logger.record(session.username, "SEARCH_FILES", keyword, "-", f"SUCCESS:{len(matches)}")
            return matches

        return self._run(session, "SEARCH_FILES", keyword, action)

    def list_files(self, session_id, username=None):
        session = self._session(session_id)
        target = username or session.username

        def action():
            entries = []
            for (owner, name), placements in sorted(self.storage.list_files().items()):
                if owner != target:
                    continue
                identifier = f"{owner}_{name}"
                level = permissions.get_level(identifier) or "private"
                locations = sorted(placements)
                first_path = placements[locations[0]]
                try:
                    size = os.path.getsize(first_path)
                    created = datetime.fromtimestamp(os.path.getctime(first_path))
                    created_text = created.isoformat(timespec="seconds")
                except OSError:
                    size, created_text = 0, "-"
                entries.append(
                    {
                        "file_name": name,
                        "identifier": identifier,
                        "owner": owner,
                        "permission": level,
                        "size": size,
                        "created": created_text,
                        "locations": locations,
                        "distribution": (
                            "replicated"
                            if len(locations) >= settings.REPLICA_COUNT
                            else "under-replicated"
                        ),
                    }
                )
            logger.record(session.username, "LIST_FILES", target, "-", f"SUCCESS:{len(entries)}")
            return entries

        return self._run(session, "LIST_FILES", target, action)

    def integrity_check(self, session_id):
        session = self._session(session_id)

        def action():
            report = self.storage.check_integrity()
            logger.record(session.username, "INTEGRITY_CHECK", "-", "-", f"SUCCESS:{len(report)} files")
            return report

        return self._run(session, "INTEGRITY_CHECK", "-", action)

    # ----- system functions -------------------------------------------------
    def status(self):
        active = [session.to_dict() for session in self.sessions.list_active()]
        servers = [
            {
                "server_id": server.server_id,
                "status": server.status,
                "path": server.directory_path,
            }
            for server in self.storage.servers
        ]
        files = [
            {"owner": owner, "file_name": name, "locations": sorted(placements)}
            for (owner, name), placements in sorted(self.storage.list_files().items())
        ]
        return {"active_clients": active, "storage_servers": servers, "files": files}

    def config(self):
        return {
            "storage_server_count": self.system_config["storage_server_count"],
            "max_clients": self.system_config["max_clients"],
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.system_config["operation_timeout"],
        }

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/) and keep config/."""
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
            _clear_directory(directory)
        settings.ensure_directories()
