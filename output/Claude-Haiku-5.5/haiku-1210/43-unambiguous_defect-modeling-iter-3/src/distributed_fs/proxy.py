"""Proxy server: authentication, sessions, permissions, locking and storage."""
import os
import shutil

from distributed_fs import auth, config, opqueue, oplog, paths, permissions
from distributed_fs.errors import (
    AuthError,
    FileNotFound,
    FSError,
    InvalidArgument,
    NotLoggedIn,
    PermissionDenied,
    StorageUnavailable,
)
from distributed_fs.sessions import SessionStore
from distributed_fs.storage import (
    MAX_FILE_BYTES,
    Storage,
    identifier_for,
    validate_name,
)


class Proxy:
    def __init__(self):
        config.ensure_config_files()
        self.system_config = config.load_system_config()
        self.timeout = int(self.system_config.get("operation_timeout", 30))
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.proxy_id = f"proxy-{os.getpid()}"
        self.storage = Storage(self.timeout)
        self.session_store = SessionStore(self.timeout)

    @property
    def active_client_count(self):
        return len(self.session_store.active_sessions())

    # ----- helpers --------------------------------------------------------
    def _require_session(self, session_id):
        if not session_id:
            raise NotLoggedIn()
        session = self.session_store.find(session_id)
        if session is None:
            raise NotLoggedIn("Session is not valid. Please log in again.")
        return session

    def _finish(self, queue_path, user, operation, ctx, result_text, code, message):
        oplog.log_operation(user, operation, ctx.get("target"), ctx.get("level"), result_text)
        opqueue.complete(queue_path, code, message)

    def _run(self, session_id, operation, target, func):
        """Run an operation with queueing, error handling and logging."""
        session = self._require_session(session_id)
        user = session["username"]
        queue_path = opqueue.enqueue(session.get("client_id", "unknown"), operation, target)
        ctx = {"target": target, "level": "-"}
        try:
            result = func(user, ctx)
        except FSError as exc:
            self._finish(queue_path, user, operation, ctx,
                         f"FAILED: {exc.message}", exc.status_code, exc.message)
            raise
        except OSError as exc:
            error = StorageUnavailable(f"Storage error: {exc}")
            self._finish(queue_path, user, operation, ctx,
                         f"FAILED: {error.message}", error.status_code, error.message)
            raise error from exc
        self._finish(queue_path, user, operation, ctx, "SUCCESS", 200, "OK")
        return result

    def _resolve(self, user, file_name):
        identifier = self.storage.resolve(user, file_name)
        if identifier is None:
            raise FileNotFound()
        entry = self.storage.get_entry(identifier)
        if entry is None:
            raise FileNotFound()
        return identifier, entry

    def _access(self, user, ctx, file_name, operation):
        identifier, entry = self._resolve(user, file_name)
        level = permissions.get_level(identifier) or "private"
        ctx["target"] = identifier
        ctx["level"] = level
        if not permissions.verify(user, operation, identifier, entry["owner"], level):
            raise PermissionDenied()
        return identifier, entry

    # ----- session management --------------------------------------------
    def login(self, client_id, username, password):
        if not auth.authenticate(username, password):
            oplog.log_operation(username or "-", "LOGIN_FAILED", "-", "-", "FAILED: invalid credentials")
            raise AuthError()
        session = self.session_store.register(client_id, username, self.max_clients)
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session["session_id"]

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.session_store.end(session_id)
        oplog.log_operation(session["username"], "LOGOUT", "-", "-", "SUCCESS")

    # ----- file operations -----------------------------------------------
    def create_file(self, session_id, file_name, permission):
        def func(user, ctx):
            permissions.validate_level(permission)
            ctx["level"] = permission
            validate_name(file_name)
            identifier = self.storage.create(user, file_name)
            ctx["target"] = identifier
            permissions.set_level(identifier, permission)
            return identifier

        return self._run(session_id, "CREATE_FILE", file_name, func)

    def read_file(self, session_id, file_name):
        def func(user, ctx):
            identifier, _ = self._access(user, ctx, file_name, "read")
            return self.storage.read(identifier)

        return self._run(session_id, "READ_FILE", file_name, func)

    def write_file(self, session_id, file_name, content):
        def func(user, ctx):
            if not isinstance(content, str):
                raise InvalidArgument("Content must be text.")
            if len(content.encode("utf-8")) > MAX_FILE_BYTES:
                raise InvalidArgument("File exceeds the 500KB size limit.")
            identifier, _ = self._access(user, ctx, file_name, "write")
            self.storage.write(identifier, content)
            return identifier

        return self._run(session_id, "WRITE_FILE", file_name, func)

    def delete_file(self, session_id, file_name):
        def func(user, ctx):
            identifier, _ = self._access(user, ctx, file_name, "delete")
            self.storage.delete(identifier)
            permissions.remove_level(identifier)
            return identifier

        return self._run(session_id, "DELETE_FILE", file_name, func)

    def search(self, session_id, keyword):
        def func(user, ctx):
            results = []
            for item in self.storage.search(keyword):
                item["permission"] = permissions.get_level(item["identifier"]) or "private"
                results.append(item)
            return results

        return self._run(session_id, "SEARCH_FILE", keyword, func)

    def list_files(self, session_id, owner=None):
        def func(user, ctx):
            target_owner = owner or user
            results = []
            for item in self.storage.list_owner(target_owner):
                item["permission"] = permissions.get_level(item["identifier"]) or "private"
                results.append(item)
            ctx["target"] = target_owner
            return results

        return self._run(session_id, "LIST_FILES", owner or "-", func)

    # ----- system operations ---------------------------------------------
    def integrity_check(self, session_id=None):
        user = "system"
        if session_id:
            session = self.session_store.find(session_id)
            if session is not None:
                user = session["username"]
        results = self.storage.integrity()
        oplog.log_operation(user, "INTEGRITY_CHECK", "-", "-", f"{len(results)} files checked")
        return results

    def status(self, session_id=None):
        return {
            "active_clients": self.session_store.active_sessions(),
            "max_clients": self.max_clients,
            "storage_servers": self.storage.server_status(),
            "file_distribution": self.storage.distribution(),
        }

    def get_config(self):
        return dict(self.system_config)

    def init(self):
        config.ensure_config_files()
        oplog.log_operation("system", "INIT", "-", "-", "SUCCESS")

    def cleanup(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                full = os.path.join(directory, entry)
                if os.path.isdir(full) and not os.path.islink(full):
                    shutil.rmtree(full, ignore_errors=True)
                else:
                    try:
                        os.remove(full)
                    except OSError:
                        pass
        paths.ensure_dirs()
        oplog.log_operation("system", "CLEANUP", "-", "-", "SUCCESS")
