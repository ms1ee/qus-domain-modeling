"""Proxy server: sessions, permissions, replication, locking and logging."""
import contextlib
import os
import re
import shutil
import time

from distributed_fs import locks, paths, protocol, settings
from distributed_fs.errors import ProxyError
from distributed_fs.operation_log import log_operation
from distributed_fs.permissions import check_access, verify_access
from distributed_fs.session import SessionStore
from distributed_fs.storage import (
    StorageServer,
    checksum_bytes,
    remove_replicas,
    repair_replicas,
    replica_states,
    write_replicas,
)

NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,200}$")


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _clear_directory(directory):
    if not os.path.isdir(directory):
        return
    for name in os.listdir(directory):
        full = os.path.join(directory, name)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except OSError:
                pass


class Proxy:
    def __init__(self):
        paths.ensure_layout()
        settings.ensure_default_configs()
        self.system_config = settings.load_system_config()
        self.timeout = self.system_config["operation_timeout"]
        self.servers = [
            StorageServer(item["server_id"], item["directory"])
            for item in self.system_config["storage_servers"]
        ]
        self.sessions = SessionStore(self.timeout)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _validate_name(file_name):
        if (
            not isinstance(file_name, str)
            or file_name in (".", "..")
            or not NAME_PATTERN.match(file_name)
        ):
            raise ProxyError(
                "Invalid file name. Use letters, digits, '.', '_' or '-' (max 200 characters).",
                400,
            )

    def _require_session(self, session_id):
        if not session_id:
            raise ProxyError("Not logged in. Please login first.", 401)
        session = self.sessions.get(session_id)
        if session is None:
            raise ProxyError("Session expired or invalid. Please login again.", 401)
        return session

    @staticmethod
    def _level(file_id):
        return settings.load_permissions().get(file_id, "private")

    @staticmethod
    def _resolve(username, file_name, index):
        """Prefer the current user's file; otherwise any user's file of that name."""
        own = "%s_%s" % (username, file_name)
        if own in index and index[own].get("owner") == username:
            return own
        for file_id in sorted(index):
            if index[file_id].get("name") == file_name:
                return file_id
        raise ProxyError("File not found.", 404)

    @staticmethod
    def _check(username, owner, level, operation, file_id):
        if not verify_access(username, owner, level, operation, file_id):
            raise ProxyError("Permission denied.", 403)

    @contextlib.contextmanager
    def _operation(self, session, operation, target):
        """Queue record + operation log bookkeeping around a file operation."""
        user = session["username"]
        ctx = {"target": target or "-", "level": "-"}
        request = protocol.Request.create(
            session["client_id"], user, operation, ctx["target"], {}
        )
        queue_path = protocol.enqueue(request)
        response = protocol.Response(200, "OK")
        try:
            yield ctx
        except ProxyError as exc:
            response = protocol.Response(exc.status_code, exc.message)
            log_operation(user, operation, ctx["target"], ctx["level"], "FAILURE: " + exc.message)
            raise
        except Exception as exc:
            response = protocol.Response(500, str(exc))
            log_operation(user, operation, ctx["target"], ctx["level"], "FAILURE: " + str(exc))
            raise
        else:
            log_operation(user, operation, ctx["target"], ctx["level"], "SUCCESS")
        finally:
            protocol.complete(queue_path, response)

    @contextlib.contextmanager
    def _file_lock(self, file_id):
        try:
            with locks.hold("file_" + file_id, self.timeout, wait=False):
                yield
        except locks.LockBusyError:
            raise ProxyError(
                "File is being written by another process, please retry later.", 423
            )

    @contextlib.contextmanager
    def _meta_lock(self):
        try:
            with locks.hold("metadata", self.timeout, wait=True):
                yield
        except locks.LockBusyError:
            raise ProxyError("System busy, please retry later.", 503)

    # ------------------------------------------------------------ session API

    def login(self, username, password):
        users = settings.load_users()
        if username not in users or users[username] != password:
            log_operation(username or "-", "LOGIN_FAILED", "-", "-", "FAILURE")
            raise ProxyError("Invalid username or password.", 401)
        pid = os.getpid()
        session_id = self.sessions.login(
            username, "client_%d" % pid, pid, self.system_config["max_clients"]
        )
        if session_id is None:
            log_operation(username, "LOGIN_REJECTED", "-", "-", "FAILURE: maximum clients reached")
            raise ProxyError("Maximum number of clients reached.", 503)
        log_operation(username, "LOGIN_SUCCESS", "-", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        session = self._require_session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "-", "SUCCESS")

    # ------------------------------------------------------------- file API

    def create_file(self, session_id, file_name, permission):
        session = self._require_session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        if permission not in settings.PERMISSION_LEVELS:
            raise ProxyError(
                "Invalid permission. Use full, writable, readonly or private.", 400
            )
        file_id = "%s_%s" % (user, file_name)
        with self._operation(session, "CREATE_FILE", file_name) as ctx:
            ctx["target"] = file_id
            ctx["level"] = permission
            with self._file_lock(file_id):
                with self._meta_lock():
                    index = settings.load_index()
                    if file_id in index:
                        raise ProxyError("File already exists.", 409)
                    written = write_replicas(self.servers, user, file_id, b"")
                    if not written:
                        raise ProxyError("No storage server is available.", 503)
                    index[file_id] = {
                        "file_id": file_id,
                        "name": file_name,
                        "owner": user,
                        "size": 0,
                        "checksum": checksum_bytes(b""),
                        "created_at": _now(),
                        "updated_at": _now(),
                    }
                    settings.save_index(index)
                    perms = settings.load_permissions()
                    perms[file_id] = permission
                    settings.save_permissions(perms)
        return {"file_id": file_id, "permission": permission}

    def read_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        with self._operation(session, "READ_FILE", file_name) as ctx:
            index = settings.load_index()
            file_id = self._resolve(user, file_name, index)
            entry = index[file_id]
            level = self._level(file_id)
            ctx["target"] = file_id
            ctx["level"] = level
            self._check(user, entry["owner"], level, "read", file_id)
            _before, _after, data = repair_replicas(
                self.servers, entry["owner"], file_id, entry["checksum"]
            )
            if data is None:
                raise ProxyError("File data is unavailable on all storage servers.", 503)
            return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._require_session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        if not isinstance(content, str):
            raise ProxyError("Content must be text.", 400)
        data = content.encode("utf-8")
        if len(data) > settings.MAX_FILE_SIZE:
            raise ProxyError("File exceeds the 500KB size limit.", 413)
        with self._operation(session, "WRITE_FILE", file_name) as ctx:
            index = settings.load_index()
            file_id = self._resolve(user, file_name, index)
            entry = index[file_id]
            level = self._level(file_id)
            ctx["target"] = file_id
            ctx["level"] = level
            self._check(user, entry["owner"], level, "write", file_id)
            with self._file_lock(file_id):
                with self._meta_lock():
                    index = settings.load_index()
                    if file_id not in index:
                        raise ProxyError("File not found.", 404)
                    entry = index[file_id]
                    written = write_replicas(self.servers, entry["owner"], file_id, data)
                    if not written:
                        raise ProxyError("No storage server is available.", 503)
                    entry["size"] = len(data)
                    entry["checksum"] = checksum_bytes(data)
                    entry["updated_at"] = _now()
                    settings.save_index(index)
        return {"file_id": file_id, "size": len(data)}

    def delete_file(self, session_id, file_name):
        session = self._require_session(session_id)
        user = session["username"]
        self._validate_name(file_name)
        with self._operation(session, "DELETE_FILE", file_name) as ctx:
            index = settings.load_index()
            file_id = self._resolve(user, file_name, index)
            entry = index[file_id]
            level = self._level(file_id)
            ctx["target"] = file_id
            ctx["level"] = level
            self._check(user, entry["owner"], level, "delete", file_id)
            with self._file_lock(file_id):
                with self._meta_lock():
                    index = settings.load_index()
                    if file_id not in index:
                        raise ProxyError("File not found.", 404)
                    owner = index[file_id]["owner"]
                    del index[file_id]
                    settings.save_index(index)
                    perms = settings.load_permissions()
                    perms.pop(file_id, None)
                    settings.save_permissions(perms)
                    remove_replicas(self.servers, owner, file_id)
        return {"file_id": file_id}

    def search_files(self, session_id, keyword):
        session = self._require_session(session_id)
        user = session["username"]
        keyword = (keyword or "").strip()
        if not keyword:
            raise ProxyError("Keyword must not be empty.", 400)
        with self._operation(session, "SEARCH_FILES", keyword):
            index = settings.load_index()
            perms = settings.load_permissions()
            results = []
            for file_id in sorted(index):
                entry = index[file_id]
                if keyword.lower() not in entry["name"].lower():
                    continue
                level = perms.get(file_id, "private")
                if not check_access(level, entry["owner"], user, "read"):
                    continue
                locations = [
                    server.server_id
                    for server in self.servers
                    if os.path.isfile(server.replica_path(entry["owner"], file_id))
                ]
                results.append({
                    "file_id": file_id,
                    "name": entry["name"],
                    "owner": entry["owner"],
                    "locations": locations,
                })
            return results

    def list_files(self, session_id, username=None):
        session = self._require_session(session_id)
        user = session["username"]
        target = username or user
        if target not in settings.load_users():
            raise ProxyError("Unknown user.", 404)
        with self._operation(session, "LIST_FILES", target):
            index = settings.load_index()
            perms = settings.load_permissions()
            results = []
            for file_id in sorted(index):
                entry = index[file_id]
                if entry["owner"] != target:
                    continue
                level = perms.get(file_id, "private")
                if target != user and not check_access(level, target, user, "read"):
                    continue
                distribution = replica_states(
                    self.servers, target, file_id, entry["checksum"]
                )
                results.append({
                    "file_id": file_id,
                    "name": entry["name"],
                    "owner": target,
                    "size": entry["size"],
                    "permission": level,
                    "distribution": distribution,
                })
            return results

    # ------------------------------------------------- integrity and status

    def integrity_check(self):
        index = settings.load_index()
        report = []
        for file_id in sorted(index):
            entry = index[file_id]
            before, after, data = repair_replicas(
                self.servers, entry["owner"], file_id, entry["checksum"]
            )
            if data is None:
                consistency = "UNRECOVERABLE"
            elif all(state == "OK" for state in before.values()):
                consistency = "CONSISTENT"
            elif all(state == "OK" for state in after.values()):
                consistency = "RECOVERED"
            else:
                consistency = "DEGRADED"
            report.append({
                "file_id": file_id,
                "consistency": consistency,
                "before": before,
                "replicas": after,
            })
            log_operation("system", "INTEGRITY_CHECK", file_id, "-", consistency)
        return report

    def status(self):
        active = self.sessions.list_active()
        index = settings.load_index()
        servers = []
        for server in self.servers:
            servers.append({
                "server_id": server.server_id,
                "directory": server.directory_path,
                "status": "ONLINE" if server.is_healthy() else "UNAVAILABLE",
                "file_count": len(server.stored_files()),
            })
        distribution = {}
        for file_id in sorted(index):
            entry = index[file_id]
            distribution[file_id] = [
                server.server_id
                for server in self.servers
                if os.path.isfile(server.replica_path(entry["owner"], file_id))
            ]
        return {
            "clients": active,
            "servers": servers,
            "distribution": distribution,
            "file_count": len(index),
        }

    # ------------------------------------------------------- system control

    def initialize(self):
        paths.ensure_layout()
        settings.ensure_default_configs()

    def cleanup(self):
        """Delete user data (servers/, clients/, logs/) and keep config/."""
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _clear_directory(directory)
        paths.ensure_layout()
