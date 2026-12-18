"""Proxy server: sessions, permission checks, locking, queues and storage replicas."""

import os
import re
import shutil
from contextlib import contextmanager

from distributed_fs import config, paths
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.logger import log_operation, now_iso
from distributed_fs.metadata import MetadataStore
from distributed_fs.op_queue import complete, enqueue
from distributed_fs.permissions import check_access, normalize_permission
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageServer, checksum

_NAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")


def validate_file_name(file_name):
    if (
        not isinstance(file_name, str)
        or not _NAME_PATTERN.fullmatch(file_name)
        or file_name in (".", "..")
    ):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters).")


class Proxy:
    def __init__(self):
        paths.ensure_base_directories()
        config.ensure_default_configs()
        self.system_config = config.load_system_config()
        paths.ensure_base_directories(self.system_config["storage_servers"])
        self.timeout = int(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.users = config.load_users()
        self.server_names = list(self.system_config["storage_servers"])
        self.servers = [StorageServer(name) for name in self.server_names]
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)
        self.metadata = MetadataStore(self.timeout)

    # ------------------------------------------------------------ helpers

    @staticmethod
    def _key(owner, file_name):
        return f"{owner}_{file_name}"

    def _session(self, session_id):
        if not session_id:
            raise FSError("Not logged in. Please login first.")
        session = self.sessions.get(session_id)
        if session is None:
            raise FSError("Session expired or invalid. Please login again.")
        return session

    def _resolve(self, username, file_name):
        files = self.metadata.load()
        own = files.get(self._key(username, file_name))
        if own is not None:
            return own
        for key in sorted(files):
            record = files[key]
            if record.get("name") == file_name:
                return record
        return None

    def _check(self, user, record, operation, target):
        granted = check_access(user, record["owner"], record["permission"], operation)
        log_operation(
            user,
            "PERMISSION_CHECK",
            target,
            "granted" if granted else "denied",
            record["permission"],
            details=f"operation={operation} owner={record['owner']}",
        )
        if not granted:
            raise FSError("Permission denied.")

    @contextmanager
    def _file_guard(self, file_name, owner, exclusive=True):
        """Lock the resource identified by the file name (temp/<filename>.lock)."""
        lock = FileLock(
            os.path.join(paths.TEMP_DIR, f"{file_name}.lock"), owner, exclusive, self.timeout
        )
        lock.acquire(wait=0.0)
        try:
            yield lock
        finally:
            lock.release()

    def _queued(self, file_name, client_id, operation, user, level, action):
        entry_id = enqueue(file_name, client_id, operation, user, self.timeout)
        status = "failed"
        try:
            result = action()
            status = "completed"
            return result
        except FSError as exc:
            log_operation(user, operation, file_name, f"failed: {exc}", level)
            raise
        finally:
            complete(file_name, entry_id, status, user, self.timeout)

    def _check_servers(self, user):
        statuses = {}
        for srv in self.servers:
            status = srv.health_status()
            if status != "healthy":
                log_operation(user, "STORAGE_UNAVAILABLE", srv.server_id, status)
                srv.ensure_directory()
                status = srv.health_status()
                log_operation(user, "STORAGE_RECOVERED", srv.server_id, status)
            statuses[srv.server_id] = status
        return statuses

    def _new_record(self, key, owner, name, level, content):
        now = now_iso()
        return {
            "key": key,
            "owner": owner,
            "name": name,
            "permission": level,
            "created": now,
            "modified": now,
            "size": len(content.encode("utf-8")),
            "checksum": checksum(content),
            "replicas": list(self.server_names),
        }

    def _read_verified(self, record, user):
        key = record["key"]
        owner = record["owner"]
        expected = record["checksum"]
        self._check_servers(user)

        good = None
        for srv in self.servers:
            text = srv.read_replica(owner, key)
            if text is not None and checksum(text) == expected:
                good = text
                break
        if good is None:
            raise FSError("No valid replica available for this file.")

        for srv in self.servers:
            text = srv.read_replica(owner, key)
            if text is None or checksum(text) != expected:
                srv.write_replica(owner, key, good)
                log_operation(
                    user, "RECOVERY", key, "success",
                    details=f"restored replica on {srv.server_id}",
                )
        return good

    # ------------------------------------------------------------ sessions

    def login(self, client_id, username, password):
        if self.users.get(username) is None or self.users.get(username) != password:
            log_operation(username, "LOGIN_FAILED", "-", "failed: invalid credentials")
            raise FSError("Invalid username or password.")
        session_id = self.sessions.create(client_id, username)
        log_operation(username, "LOGIN_SUCCESS", "-", "success", details=f"client={client_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.remove(session_id)
        log_operation(session["username"], "LOGOUT", "-", "success")

    # ------------------------------------------------------------ file operations

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        level = normalize_permission(permission)
        if level is None:
            raise FSError("Invalid permission. Use writable, readonly, or private.")
        key = self._key(user, file_name)

        def action():
            with self._file_guard(file_name, user, True):
                if key in self.metadata.load():
                    raise FSError("File already exists.")
                self._check_servers(user)
                for srv in self.servers:
                    srv.write_replica(user, key, "")
                record = self._new_record(key, user, file_name, level, "")
                self.metadata.update(lambda files: files.__setitem__(key, record))
            log_operation(user, "CREATE_FILE", file_name, "success", level)
            return record

        return self._queued(
            file_name, session["client_id"], "CREATE_FILE", user, level, action
        )

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        record = self._resolve(user, file_name)
        if record is None:
            raise FSError("File not found.")
        self._check(user, record, "read", file_name)

        def action():
            with self._file_guard(record["name"], user, exclusive=False):
                content = self._read_verified(record, user)
            log_operation(user, "READ_FILE", file_name, "success", record["permission"])
            return content

        return self._queued(
            record["name"], session["client_id"], "READ_FILE", user,
            record["permission"], action,
        )

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        if not isinstance(content, str):
            content = str(content)
        if len(content.encode("utf-8")) > self.max_file_size:
            raise FSError(f"File exceeds the maximum size of {self.max_file_size} bytes.")
        record = self._resolve(user, file_name)
        if record is None:
            raise FSError("File not found.")
        self._check(user, record, "write", file_name)
        key = record["key"]
        owner = record["owner"]

        def action():
            with self._file_guard(record["name"], user, True):
                self._check_servers(user)
                for srv in self.servers:
                    srv.write_replica(owner, key, content)

                def mutate(files):
                    current = files.get(key)
                    if current is None:
                        raise FSError("File not found.")
                    current["size"] = len(content.encode("utf-8"))
                    current["checksum"] = checksum(content)
                    current["modified"] = now_iso()
                    current["replicas"] = list(self.server_names)

                self.metadata.update(mutate)
            log_operation(user, "WRITE_FILE", file_name, "success", record["permission"])

        self._queued(
            record["name"], session["client_id"], "WRITE_FILE", user,
            record["permission"], action,
        )

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        validate_file_name(file_name)
        record = self._resolve(user, file_name)
        if record is None:
            raise FSError("File not found.")
        self._check(user, record, "delete", file_name)
        key = record["key"]
        owner = record["owner"]

        def action():
            with self._file_guard(record["name"], user, True):
                for srv in self.servers:
                    srv.remove_replica(owner, key)
                self.metadata.update(lambda files: files.pop(key, None))
            log_operation(user, "DELETE_FILE", file_name, "success", record["permission"])

        self._queued(
            record["name"], session["client_id"], "DELETE_FILE", user,
            record["permission"], action,
        )

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        needle = str(keyword).lower()
        files = self.metadata.load()
        results = []
        for key in sorted(files):
            record = files[key]
            if needle not in record.get("name", "").lower() and needle not in key.lower():
                continue
            if not check_access(user, record["owner"], record["permission"], "read"):
                continue
            locations = [
                srv.server_id for srv in self.servers if srv.has_replica(record["owner"], key)
            ]
            results.append({
                "name": record["name"],
                "owner": record["owner"],
                "permission": record["permission"],
                "locations": locations,
            })
        log_operation(user, "SEARCH_FILE", keyword, f"{len(results)} matches")
        return results

    def list_files(self, session_id, target=None):
        session = self._session(session_id)
        user = session["username"]
        owner = target or user
        if owner != user and owner not in self.users:
            raise FSError(f"Unknown user: {owner}")
        files = self.metadata.load()
        items = []
        for key in sorted(files):
            record = files[key]
            if record["owner"] != owner:
                continue
            if owner != user and not check_access(user, owner, record["permission"], "list"):
                continue
            distribution = {
                srv.server_id: ("present" if srv.has_replica(owner, key) else "missing")
                for srv in self.servers
            }
            items.append({
                "name": record["name"],
                "owner": owner,
                "permission": record["permission"],
                "size": record.get("size", 0),
                "distribution": distribution,
            })
        log_operation(user, "LIST_FILES", owner, f"{len(items)} files")
        return items

    # ------------------------------------------------------------ system operations

    def integrity_check(self):
        files = self.metadata.load()
        report = []
        for key in sorted(files):
            record = files[key]
            statuses = {}
            for srv in self.servers:
                text = srv.read_replica(record["owner"], key)
                if text is None:
                    statuses[srv.server_id] = "missing"
                elif checksum(text) != record["checksum"]:
                    statuses[srv.server_id] = "inconsistent"
                else:
                    statuses[srv.server_id] = "ok"
            consistent = all(value == "ok" for value in statuses.values())
            report.append({
                "file": key,
                "name": record["name"],
                "owner": record["owner"],
                "replicas": statuses,
                "consistent": consistent,
            })
        log_operation("system", "INTEGRITY_CHECK", "all", f"{len(report)} files checked")
        return report

    def status(self):
        files = self.metadata.load()
        servers = {srv.server_id: srv.health_status() for srv in self.servers}
        replica_counts = {
            srv.server_id: sum(
                1 for key, rec in files.items() if srv.has_replica(rec["owner"], key)
            )
            for srv in self.servers
        }
        return {
            "active_sessions": self.sessions.active_count(),
            "max_clients": int(self.system_config["max_clients"]),
            "servers": servers,
            "replica_counts": replica_counts,
            "file_count": len(files),
        }

    def get_config(self):
        return dict(self.system_config)

    def init(self):
        paths.ensure_base_directories(self.server_names)
        config.ensure_default_configs()
        return "System initialized."

    def cleanup(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for name in os.listdir(directory):
                full = os.path.join(directory, name)
                try:
                    if os.path.isdir(full) and not os.path.islink(full):
                        shutil.rmtree(full, ignore_errors=True)
                    else:
                        os.remove(full)
                except OSError:
                    pass
        paths.ensure_base_directories(self.server_names)
        self.sessions.clear()
        log_operation("system", "CLEANUP", "all", "success")
        return "System cleaned up."
