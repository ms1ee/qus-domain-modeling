"""Proxy server: coordinates sessions, permissions, locks, catalog and storage."""

import contextlib
import hashlib
import os
import shutil
import threading

from distributed_fs import auth, catalog, oplog, opqueue, permissions, sessions, settings, storage
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock, LockBusyError

BUSY_MESSAGE = "File is being written by another process, please retry later."


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _clear_directory(path):
    os.makedirs(path, exist_ok=True)
    for name in os.listdir(path):
        target = os.path.join(path, name)
        if os.path.isdir(target) and not os.path.islink(target):
            shutil.rmtree(target, ignore_errors=True)
        else:
            try:
                os.remove(target)
            except OSError:
                pass


class Proxy:
    def __init__(self):
        settings.ensure_default_configs()
        self.system_config = settings.load_system_config()
        self.storage = storage.StorageCluster(self.system_config["storage_servers"])
        self.max_file_bytes = int(self.system_config["max_file_size_kb"]) * 1024
        self.timeout = float(self.system_config["operation_timeout"])
        self._mutex = threading.RLock()

    # ------------------------------------------------------------------ helpers

    @contextlib.contextmanager
    def _file_lock(self, file_id, shared):
        digest = hashlib.sha256(file_id.encode("utf-8")).hexdigest()[:32]
        lock = FileLock(
            os.path.join(settings.TEMP_DIR, "lock_file_%s.lock" % digest),
            shared=shared,
            timeout=self.timeout,
            wait=False,
        )
        try:
            lock.acquire()
        except LockBusyError:
            raise FSError(BUSY_MESSAGE) from None
        try:
            yield
        finally:
            lock.release()

    def _session(self, session_id):
        return sessions.get_session(session_id)

    def _update_record(self, file_id, **fields):
        def mutate(records):
            record = records.get(file_id)
            if isinstance(record, dict):
                record.update(fields)
                record["modified"] = catalog.now_iso()
        catalog.update(mutate)

    def _describe(self, file_id, record):
        distribution = self.storage.distribution(record["owner"], file_id)
        return {
            "file_id": file_id,
            "owner": record.get("owner"),
            "file_name": record.get("file_name"),
            "permission": record.get("permission"),
            "size": record.get("size", 0),
            "distribution": distribution,
        }

    def _run(self, info, operation, target, work):
        """Queue the request, run it under the operation mutex, log and complete it."""
        username = info["username"]
        queue_path = opqueue.enqueue(info["client_id"], username, operation, target, self.timeout)
        try:
            with self._mutex:
                result = work()
        except Exception as exc:
            opqueue.complete(queue_path, False, str(exc))
            oplog.log_operation(username, operation, target, "FAILED", str(exc))
            raise
        opqueue.complete(queue_path, True, "OK")
        oplog.log_operation(username, operation, target, "SUCCESS", "-")
        return result

    # ------------------------------------------------------------ sessions

    def login(self, username, password):
        try:
            auth.authenticate(username, password)
            session_id = sessions.create_session(username, int(self.system_config["max_clients"]))
        except FSError as exc:
            oplog.log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        oplog.log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", "session=%s" % session_id)
        return session_id

    def logout(self, session_id):
        info = sessions.end_session(session_id)
        oplog.log_operation(info["username"], "LOGOUT", "-", "SUCCESS", "session=%s" % session_id)
        return "Logged out successfully."

    # ------------------------------------------------------------ file operations

    def create_file(self, session_id, file_name, permission):
        info = self._session(session_id)
        user = info["username"]

        def work():
            catalog.validate_file_name(file_name)
            if permission not in permissions.LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            file_id = catalog.file_id_for(user, file_name)
            data = b""
            checksum = _sha256(data)

            def reserve(records):
                if file_id in records:
                    raise FSError("File already exists.")
                records[file_id] = catalog.make_record(user, file_name, permission, 0, checksum, [])

            catalog.update(reserve)
            try:
                with self._file_lock(file_id, shared=False):
                    replicas = self.storage.store(user, file_id, data)
            except Exception:
                catalog.update(lambda records: records.pop(file_id, None))
                raise
            self._update_record(file_id, replicas=replicas)
            return "File created successfully."

        return self._run(info, "CREATE_FILE", file_name, work)

    def read_file(self, session_id, file_name):
        info = self._session(session_id)
        user = info["username"]

        def work():
            file_id, record = catalog.resolve(user, file_name)
            permissions.check_access(user, record["owner"], file_id, record["permission"],
                                     permissions.OP_READ)
            with self._file_lock(file_id, shared=True):
                outcome = self.storage.verify_and_repair(record["owner"], file_id,
                                                         record["checksum"])
            if outcome["data"] is None:
                raise FSError("File data is unavailable on all storage servers.")
            if outcome["repaired"]:
                self._update_record(file_id, replicas=outcome["replicas"])
                oplog.log_operation(user, "REPLICA_RECOVERY", file_id, "SUCCESS",
                                    "repaired=%s" % ",".join(outcome["repaired"]))
            return outcome["data"].decode("utf-8", errors="replace")

        return self._run(info, "READ_FILE", file_name, work)

    def write_file(self, session_id, file_name, content):
        info = self._session(session_id)
        user = info["username"]

        def work():
            data = content.encode("utf-8")
            if len(data) > self.max_file_bytes:
                raise FSError("File exceeds the 500KB size limit.")
            file_id, record = catalog.resolve(user, file_name)
            permissions.check_access(user, record["owner"], file_id, record["permission"],
                                     permissions.OP_WRITE)
            with self._file_lock(file_id, shared=False):
                replicas = self.storage.store(record["owner"], file_id, data)
                self._update_record(file_id, size=len(data), checksum=_sha256(data),
                                    replicas=replicas)
            return "File written successfully."

        return self._run(info, "WRITE_FILE", file_name, work)

    def delete_file(self, session_id, file_name):
        info = self._session(session_id)
        user = info["username"]

        def work():
            file_id, record = catalog.resolve(user, file_name)
            permissions.check_access(user, record["owner"], file_id, record["permission"],
                                     permissions.OP_DELETE)
            with self._file_lock(file_id, shared=False):
                self.storage.delete(record["owner"], file_id)
                catalog.update(lambda records: records.pop(file_id, None))
            return "File deleted successfully."

        return self._run(info, "DELETE_FILE", file_name, work)

    def search_files(self, session_id, keyword):
        info = self._session(session_id)

        def work():
            needle = keyword.lower()
            return [
                self._describe(fid, rec)
                for fid, rec in catalog.list_records()
                if needle in str(rec.get("file_name", "")).lower()
            ]

        return self._run(info, "SEARCH_FILE", keyword, work)

    def list_files(self, session_id, owner=None):
        info = self._session(session_id)
        target = owner or info["username"]

        def work():
            return [self._describe(fid, rec) for fid, rec in catalog.list_records(target)]

        return self._run(info, "LIST_FILES", target, work)

    def integrity_check(self, session_id):
        info = self._session(session_id)

        def work():
            restored_servers = self.storage.restore_server_dirs()
            report = []
            for file_id, record in catalog.list_records():
                item = {
                    "file_id": file_id,
                    "owner": record.get("owner"),
                    "file_name": record.get("file_name"),
                }
                try:
                    with self._file_lock(file_id, shared=False):
                        outcome = self.storage.verify_and_repair(
                            record["owner"], file_id, record["checksum"])
                except FSError:
                    item.update(statuses={}, repaired=[], result="BUSY")
                    report.append(item)
                    continue
                if outcome["data"] is None:
                    result = "LOST"
                elif outcome["repaired"]:
                    result = "REPAIRED"
                elif all(s == storage.OK for s in outcome["before"].values()):
                    result = "CONSISTENT"
                else:
                    result = "DEGRADED"
                if outcome["data"] is not None:
                    self._update_record(file_id, replicas=outcome["replicas"])
                item.update(statuses=outcome["before"], repaired=outcome["repaired"],
                            result=result)
                report.append(item)
            return {"restored_servers": restored_servers, "files": report}

        return self._run(info, "INTEGRITY_CHECK", "*", work)

    # ------------------------------------------------------------ system

    def system_status(self):
        files = {}
        for fid, rec in catalog.list_records():
            distribution = self.storage.distribution(rec["owner"], fid)
            files[fid] = {
                "owner": rec.get("owner"),
                "locations": [s for s, present in distribution.items() if present],
            }
        return {
            "active_clients": sessions.active_sessions(),
            "servers": self.storage.health(),
            "files": files,
        }

    def init_system(self):
        settings.ensure_default_configs()
        return "System initialized."

    def cleanup_system(self):
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
            _clear_directory(directory)
        settings.ensure_dirs()
        catalog.update(lambda records: records.clear())
        return "System cleaned up."
