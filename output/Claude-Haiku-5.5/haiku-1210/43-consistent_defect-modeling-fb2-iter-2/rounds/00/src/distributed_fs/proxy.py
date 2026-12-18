"""Proxy server: coordinates sessions, permissions, storage, locks and logging."""
import os
import shutil
import time

from distributed_fs.config_store import ensure_config, load_system_config
from distributed_fs.errors import FSError
from distributed_fs.file_index import (all_records, get_record, make_identifier,
                                       put_record, remove_record, update_record)
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_event
from distributed_fs.op_queue import OperationQueue
from distributed_fs.paths import (CLIENTS_DIR, LOGS_DIR, SERVER_IDS, SERVERS_DIR,
                                  ensure_directories)
from distributed_fs.permissions import (OP_DELETE, OP_READ, OP_WRITE, check_permission,
                                        describe_permission, is_allowed,
                                        normalize_permission)
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageCluster

BUSY_MESSAGE = "File is being written by another process. Please retry later."
INVALID_NAME_CHARS = '/\\:*?"<>|'


def validate_file_name(file_name):
    if (not file_name or file_name in (".", "..") or file_name.startswith(".")
            or len(file_name) > 200
            or any(ch in INVALID_NAME_CHARS or ord(ch) < 32 for ch in file_name)):
        raise FSError("Invalid file name.")


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _file_lock_name(identifier):
    return f"file_{identifier}"


class Proxy:
    def __init__(self):
        self.initialize()
        self.system_config = load_system_config()
        self.storage = StorageCluster(self.system_config.get("storage_servers", list(SERVER_IDS)))
        self.sessions = SessionManager(self.system_config.get("max_clients", 3))
        self.max_file_size = int(self.system_config.get("max_file_size", 500 * 1024))
        self.client_token = f"client_{os.getpid()}"
        self.last_version = None

    # ----------------------------------------------------------------- system
    def initialize(self):
        ensure_directories()
        ensure_config()
        return "System initialized."

    def cleanup_data(self):
        for root in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(root):
                continue
            for name in os.listdir(root):
                path = os.path.join(root, name)
                try:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        os.remove(path)
                except OSError:
                    pass
        ensure_directories()
        log_event("system", "CLEANUP", "-", "SUCCESS", "user data removed")
        return "System cleaned up."

    def status_report(self):
        active = self.sessions.active_sessions()
        distribution = {}
        for ident, rec in sorted(all_records().items()):
            locations = self.storage.locations(rec.get("owner", ""), ident)
            if locations:
                distribution[ident] = locations
        return {
            "active_sessions": len(active),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.status(),
            "distribution": distribution,
        }

    # --------------------------------------------------------------- sessions
    def login(self, username, password):
        return self.sessions.login(username, password, self.client_token, os.getpid())

    def logout(self, session_id):
        username = self.sessions.logout(session_id)
        if not username:
            raise FSError("Not logged in.")
        return username

    def _username(self, session_id):
        return self.sessions.get_username(session_id)

    def _authorize(self, user, owner, level, operation, target):
        if not check_permission(user, owner, level, operation, target):
            raise FSError("Permission denied.")

    # ------------------------------------------------------------ resolution
    def _resolve(self, username, file_name):
        """Own file first, otherwise another user's file with the same name."""
        validate_file_name(file_name)
        records = all_records()
        own_id = make_identifier(username, file_name)
        own = records.get(own_id)
        if (own and own.get("owner") == username and own.get("file_name") == file_name
                and self.storage.locations(username, own_id)):
            return own_id, own
        for ident in sorted(records):
            rec = records[ident]
            if rec.get("file_name") != file_name or rec.get("owner") == username:
                continue
            if self.storage.locations(rec.get("owner", ""), ident):
                return ident, rec
        raise FSError("File not found.")

    def _describe(self, ident, rec):
        owner = rec.get("owner", "")
        states, _ = self.storage.inspect(owner, ident)
        return {
            "identifier": ident,
            "file_name": rec.get("file_name"),
            "owner": owner,
            "permission": rec.get("permission"),
            "size": rec.get("size", 0),
            "version": rec.get("version", 0),
            "replicas": states,
        }

    def _repair_if_idle(self, owner, ident):
        lock = FileLock(_file_lock_name(ident), wait=0)
        if not lock.try_acquire():
            return []
        try:
            states, _ = self.storage.inspect(owner, ident)
            if any(v != "ok" for v in states.values()):
                repaired = self.storage.recover(owner, ident)
                if repaired:
                    log_event("system", "RECOVER_REPLICA", ident, "SUCCESS",
                              f"servers={','.join(repaired)}")
                return repaired
            return []
        finally:
            lock.release()

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        username = self._username(session_id)
        target = file_name
        try:
            validate_file_name(file_name)
            level = normalize_permission(permission)
            if level is None:
                raise FSError("Invalid permission. Use writable, readonly, private, or shared.")
            ident = make_identifier(username, file_name)
            target = ident
            with FileLock(_file_lock_name(ident), wait=0, busy_message=BUSY_MESSAGE):
                if self.storage.locations(username, ident):
                    raise FSError("File already exists.")
                self.storage.write_replicas(username, ident, "")
                put_record(ident, {
                    "owner": username,
                    "file_name": file_name,
                    "permission": level,
                    "created": _now(),
                    "modified": _now(),
                    "size": 0,
                    "version": 1,
                })
        except FSError as exc:
            log_event(username, "CREATE_FILE", target, "FAILURE", str(exc))
            raise
        log_event(username, "CREATE_FILE", target, "SUCCESS", f"permission={level}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        username = self._username(session_id)
        target = file_name
        try:
            ident, rec = self._resolve(username, file_name)
            target = ident
            owner = rec.get("owner", "")
            self._authorize(username, owner, rec.get("permission"), OP_READ, ident)
            self._repair_if_idle(owner, ident)
            content = self.storage.read_content(owner, ident)
            self.last_version = f"{ident}#{rec.get('version', 0)}"
        except FSError as exc:
            log_event(username, "READ_FILE", target, "FAILURE", str(exc))
            raise
        log_event(username, "READ_FILE", target, "SUCCESS", f"owner={owner}")
        return content

    def file_version(self, session_id, file_name):
        username = self._username(session_id)
        ident, rec = self._resolve(username, file_name)
        self._authorize(username, rec.get("owner", ""), rec.get("permission"), OP_READ, ident)
        return f"{ident}#{rec.get('version', 0)}"

    def write_file(self, session_id, file_name, content):
        username = self._username(session_id)
        target = file_name
        version = None
        ident = None
        try:
            validate_file_name(file_name)
            if len(content.encode("utf-8")) > self.max_file_size:
                raise FSError("File exceeds the maximum allowed size of 500KB.")
            ident, rec = self._resolve(username, file_name)
            target = ident
            owner = rec.get("owner", "")
            self._authorize(username, owner, rec.get("permission"), OP_WRITE, ident)
            with FileLock(_file_lock_name(ident), wait=0, busy_message=BUSY_MESSAGE):
                current = get_record(ident) or rec
                version = int(current.get("version", 0)) + 1
                queue = OperationQueue(ident)
                entry_id = queue.enqueue(self.client_token, "WRITE")
                try:
                    self.storage.write_replicas(owner, ident, content)
                    self.storage.recover(owner, ident)
                    update_record(ident, {
                        "size": len(content.encode("utf-8")),
                        "version": version,
                        "modified": _now(),
                    })
                except Exception:
                    queue.complete(entry_id, "FAILURE")
                    raise
                queue.complete(entry_id, "SUCCESS")
        except FSError as exc:
            log_event(username, "WRITE_FILE", target, "FAILURE", str(exc))
            raise
        self.last_version = f"{ident}#{version}"
        log_event(username, "WRITE_FILE", ident, "SUCCESS", f"version={version}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        username = self._username(session_id)
        target = file_name
        try:
            ident, rec = self._resolve(username, file_name)
            target = ident
            owner = rec.get("owner", "")
            self._authorize(username, owner, rec.get("permission"), OP_DELETE, ident)
            with FileLock(_file_lock_name(ident), wait=0, busy_message=BUSY_MESSAGE):
                queue = OperationQueue(ident)
                entry_id = queue.enqueue(self.client_token, "DELETE")
                try:
                    self.storage.delete_replicas(owner, ident)
                    remove_record(ident)
                except Exception:
                    queue.complete(entry_id, "FAILURE")
                    raise
                queue.complete(entry_id, "SUCCESS")
        except FSError as exc:
            log_event(username, "DELETE_FILE", target, "FAILURE", str(exc))
            raise
        log_event(username, "DELETE_FILE", ident, "SUCCESS", f"owner={owner}")
        return "File deleted successfully."

    def list_files(self, session_id, owner=None):
        username = self._username(session_id)
        target_owner = owner or username
        results = []
        for ident, rec in sorted(all_records().items()):
            if rec.get("owner") != target_owner:
                continue
            if not self.storage.locations(target_owner, ident):
                continue
            if not is_allowed(username, target_owner, rec.get("permission"), OP_READ):
                continue
            results.append(self._describe(ident, rec))
        log_event(username, "LIST_FILES", target_owner, "SUCCESS", f"count={len(results)}")
        return results

    def search_files(self, session_id, keyword):
        username = self._username(session_id)
        needle = keyword.lower()
        results = []
        for ident, rec in sorted(all_records().items()):
            name = rec.get("file_name", "")
            if needle not in name.lower():
                continue
            owner = rec.get("owner", "")
            if not self.storage.locations(owner, ident):
                continue
            if not is_allowed(username, owner, rec.get("permission"), OP_READ):
                continue
            results.append(self._describe(ident, rec))
        log_event(username, "SEARCH_FILES", keyword, "SUCCESS", f"count={len(results)}")
        return results

    def integrity_check(self):
        report = []
        for ident, rec in sorted(all_records().items()):
            owner = rec.get("owner", "")
            lock = FileLock(_file_lock_name(ident), wait=0)
            if not lock.try_acquire():
                report.append({"identifier": ident, "file_name": rec.get("file_name"),
                               "owner": owner, "replicas": {}, "status": "BUSY"})
                continue
            try:
                states, reference = self.storage.inspect(owner, ident)
                was_consistent = reference is not None and all(v == "ok" for v in states.values())
                if not was_consistent:
                    self.storage.recover(owner, ident)
                    states, reference = self.storage.inspect(owner, ident)
            finally:
                lock.release()

            if reference is None:
                status = "MISSING"
            else:
                size_ok = len(reference.encode("utf-8")) == int(rec.get("size", -1))
                all_ok = all(v == "ok" for v in states.values()) and size_ok
                if all_ok:
                    status = "CONSISTENT" if was_consistent else "REPAIRED"
                else:
                    status = "INCONSISTENT"
            report.append({"identifier": ident, "file_name": rec.get("file_name"),
                           "owner": owner, "replicas": states, "status": status})
        log_event("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}")
        return report

    def describe_permission_for(self, level):
        return describe_permission(level)
