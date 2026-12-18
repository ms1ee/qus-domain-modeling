"""Proxy server: validates sessions, enforces permissions, serializes writes and drives storage servers."""

import os
import shutil

from distributed_fs import auth, config, logger, opqueue, permissions, storage
from distributed_fs.filelock import ResourceLock
from distributed_fs.protocol import (
    FSError,
    Request,
    Response,
    STATUS_AUTH_FAILED,
    STATUS_BUSY,
    STATUS_ERROR,
    STATUS_NOT_FOUND,
    STATUS_NOT_LOGGED_IN,
    STATUS_OK,
    STATUS_PERMISSION_DENIED,
)
from distributed_fs.session import SessionStore


class Proxy:
    """Entry point used by clients. File operations are identified by session id."""

    def __init__(self):
        config.ensure_layout()
        self.system_config = config.load_system_config()
        self.timeout = int(self.system_config["operation_timeout"])
        self.sessions = SessionStore(int(self.system_config["max_clients"]), self.timeout)

    # ----- internal helpers -----

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in. Please login first.", STATUS_NOT_LOGGED_IN)
        return session

    @staticmethod
    def _locate(file_name, username):
        found = storage.find_file(file_name, username)
        if found is None:
            raise FSError("File not found.", STATUS_NOT_FOUND)
        return found

    @staticmethod
    def _require(session, owner, ident, action):
        if not permissions.check(session["username"], owner, ident, action, session["client_id"]):
            raise FSError("Permission denied.", STATUS_PERMISSION_DENIED)

    def _file_lock(self, ident):
        lock = ResourceLock(f"file_{ident}", self.timeout)
        if not lock.acquire(wait=0):
            raise FSError("File is being written by another process, please retry later.", STATUS_BUSY)
        return lock

    def _run(self, session, op_type, target, operation, parameters=None):
        """Queue the request, execute it, log the outcome and return a Response."""
        request = Request(
            operation_type=op_type,
            user_id=session["username"],
            client_id=session["client_id"],
            target_file=target or "",
            parameters=dict(parameters or {}),
        )
        queue_name = opqueue.enqueue(request)
        try:
            data = operation()
        except FSError as exc:
            opqueue.finish(queue_name, opqueue.FAILED, exc.message)
            logger.log_operation(session["username"], session["client_id"], op_type, target, "-",
                                 f"FAILED: {exc.message}")
            return Response(exc.status_code, exc.message)
        except Exception as exc:  # never let a storage problem crash the shell
            message = f"Internal error: {exc}"
            opqueue.finish(queue_name, opqueue.FAILED, message)
            logger.log_operation(session["username"], session["client_id"], op_type, target, "-",
                                 f"FAILED: {message}")
            return Response(STATUS_ERROR, message)
        opqueue.finish(queue_name, opqueue.DONE)
        logger.log_operation(session["username"], session["client_id"], op_type, target, "-", "SUCCESS")
        return Response(STATUS_OK, "OK", data)

    @staticmethod
    def _unwrap(response):
        if response.status_code != STATUS_OK:
            raise FSError(response.message, response.status_code)
        return response.data

    @staticmethod
    def _describe(entry, username):
        owner, ident = entry["owner"], entry["ident"]
        level = permissions.get_level(ident)
        return {
            "name": entry["name"],
            "owner": owner,
            "identifier": ident,
            "permission": level,
            "readable": permissions.is_allowed(username, owner, level, "read"),
            "replicas": storage.replica_states(owner, ident),
        }

    # ----- session management -----

    def login(self, client_id, username, password):
        if not auth.authenticate(username, password):
            logger.log_operation(username, client_id, "LOGIN_FAILED", "-", "-", "FAILED")
            raise FSError("Invalid username or password.", STATUS_AUTH_FAILED)
        session_id = self.sessions.register(client_id, username, os.getpid())
        logger.log_operation(username, client_id, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self.sessions.unregister(session_id)
        if session:
            logger.log_operation(session["username"], session["client_id"], "LOGOUT", "-", "-", "SUCCESS")
        return session is not None

    # ----- file operations -----

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        level = (permission or "").lower()

        def operation():
            if level not in config.PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use full, writable, readonly or private.")
            storage.validate_file_name(file_name)
            ident = storage.identifier(user, file_name)
            lock = self._file_lock(ident)
            try:
                if storage.file_exists(user, ident):
                    raise FSError("File already exists.")
                if not storage.write_all(user, ident, b""):
                    raise FSError("No storage server is available.")
                permissions.set_level(ident, level)
                storage.bump_version(file_name)
            finally:
                lock.release()
            return ident

        return self._unwrap(self._run(session, "CREATE_FILE", file_name, operation, {"permission": level}))

    def read_file(self, session_id, file_name):
        session = self._session(session_id)

        def operation():
            owner, ident = self._locate(file_name, session["username"])
            self._require(session, owner, ident, "read")
            storage.recover_file(owner, ident)
            return storage.read_text(owner, ident)

        return self._unwrap(self._run(session, "READ_FILE", file_name, operation))

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)

        def operation():
            data = content.encode("utf-8")
            if len(data) > config.MAX_FILE_SIZE:
                raise FSError("File exceeds the 500KB size limit.")
            owner, ident = self._locate(file_name, session["username"])
            self._require(session, owner, ident, "write")
            lock = self._file_lock(ident)
            try:
                if not storage.write_all(owner, ident, data):
                    raise FSError("No storage server is available.")
                storage.bump_version(file_name)
            finally:
                lock.release()
            return None

        return self._unwrap(self._run(session, "WRITE_FILE", file_name, operation))

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)

        def operation():
            owner, ident = self._locate(file_name, session["username"])
            self._require(session, owner, ident, "delete")
            lock = self._file_lock(ident)
            try:
                if storage.delete_all(owner, ident) == 0:
                    raise FSError("File not found.", STATUS_NOT_FOUND)
                permissions.remove_level(ident)
                storage.bump_version(file_name)
            finally:
                lock.release()
            return None

        return self._unwrap(self._run(session, "DELETE_FILE", file_name, operation))

    def search_files(self, session_id, keyword):
        session = self._session(session_id)

        def operation():
            needle = keyword.lower()
            return [self._describe(entry, session["username"])
                    for entry in storage.scan_files() if needle in entry["name"].lower()]

        return self._unwrap(self._run(session, "SEARCH_FILES", keyword, operation))

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        target_owner = owner or session["username"]

        def operation():
            return [self._describe(entry, session["username"])
                    for entry in storage.scan_files() if entry["owner"] == target_owner]

        return self._unwrap(self._run(session, "LIST_FILES", target_owner, operation))

    # ----- system operations -----

    def integrity_check(self):
        entries = storage.scan_files()
        repairs = {r["ident"]: r["servers"] for r in storage.recover_all()}
        results = []
        for entry in entries:
            owner, ident = entry["owner"], entry["ident"]
            states = storage.replica_states(owner, ident)
            digests = {}
            for server, state in states.items():
                if state == storage.REPLICA_OK:
                    digests[server] = storage.checksum(storage.replica_path(server, owner, ident))
            text_ok = True
            if digests:
                first = storage.replica_path(next(iter(digests)), owner, ident)
                try:
                    with open(first, "rb") as handle:
                        handle.read().decode("utf-8")
                except (OSError, UnicodeDecodeError):
                    text_ok = False
            if not digests:
                status = "LOST"
            elif len(set(digests.values())) > 1:
                status = "INCONSISTENT"
            elif len(digests) < config.REPLICA_COUNT:
                status = "DEGRADED"
            elif not text_ok:
                status = "CORRUPTED"
            else:
                status = "CONSISTENT"
            results.append({
                "name": entry["name"],
                "owner": owner,
                "identifier": ident,
                "replicas": states,
                "repaired": repairs.get(ident, []),
                "status": status,
            })
        return results

    def system_status(self):
        clients = [{"client_id": s["client_id"], "username": s["username"], "login_time": s["login_time"]}
                   for s in self.sessions.active()]
        counts = {server: 0 for server in config.STORAGE_SERVERS}
        files = {}
        for entry in storage.scan_files():
            states = storage.replica_states(entry["owner"], entry["ident"])
            holders = [server for server, state in states.items() if state == storage.REPLICA_OK]
            files[entry["ident"]] = holders
            for server in holders:
                counts[server] += 1
        servers = {server: {"status": storage.server_status(server), "files": counts[server]}
                   for server in config.STORAGE_SERVERS}
        return {
            "clients": clients,
            "max_clients": int(self.system_config["max_clients"]),
            "servers": servers,
            "files": files,
        }

    def show_config(self):
        return {
            "storage_server_count": len(config.STORAGE_SERVERS),
            "max_clients": int(self.system_config["max_clients"]),
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": int(self.system_config["operation_timeout"]),
            "max_file_size": config.MAX_FILE_SIZE,
        }

    def init_system(self):
        config.ensure_layout()

    def cleanup_system(self):
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        config.ensure_layout()
