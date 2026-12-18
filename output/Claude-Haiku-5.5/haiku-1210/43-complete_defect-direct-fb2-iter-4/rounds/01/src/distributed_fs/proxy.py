"""Proxy server: authenticates users, enforces permissions and coordinates storage servers."""

import os
import shutil
import time
from contextlib import contextmanager

from distributed_fs import auth, opqueue, permissions, session, storage
from distributed_fs.config import (
    CLIENTS_DIR,
    FILE_NAME_PATTERN,
    LOGS_DIR,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    SERVERS_DIR,
    STORAGE_SERVERS,
    ensure_layout,
    load_system_config,
    read_json,
    write_json_atomic,
)
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import log_operation

BUSY_WRITE_MESSAGE = "File is being written by another process, please retry later."


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _clear_directory(path):
    os.makedirs(path, exist_ok=True)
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
    """Front-end server used by every client process."""

    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.storage_servers = list(STORAGE_SERVERS)
        self.max_clients = int(self.system_config["max_clients"])
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ------------------------------------------------------------------ helpers
    def _require_session(self, session_id):
        sess = session.get_session(session_id) if session_id else None
        if sess is None:
            raise FSError("Not logged in. Please login first.")
        return sess

    @staticmethod
    def _validate_name(file_name):
        if not isinstance(file_name, str) or not FILE_NAME_PATTERN.match(file_name):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")

    @staticmethod
    def _load_meta():
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def _update_meta(self, mutator):
        with FileLock("metadata", wait_timeout=self.operation_timeout,
                      stale_after=self.operation_timeout,
                      busy_message="Metadata is busy, please retry later."):
            meta = self._load_meta()
            result = mutator(meta)
            write_json_atomic(PERMISSIONS_FILE, meta)
            return result

    @staticmethod
    def _find(user, file_name, meta):
        own_id = f"{user}_{file_name}"
        if own_id in meta:
            return own_id
        for file_id in sorted(meta):
            if meta[file_id].get("name") == file_name:
                return file_id
        raise FSError("File not found.")

    def _file_lock(self, file_id):
        return FileLock(f"file_{file_id}", wait_timeout=0,
                        stale_after=self.operation_timeout,
                        busy_message=BUSY_WRITE_MESSAGE)

    @contextmanager
    def _operation(self, user, client_id, operation, target):
        """Record a queue entry for a mutating operation and log failures."""
        record = opqueue.record(client_id, operation, target)
        try:
            yield
        except Exception as exc:
            opqueue.complete(record, "failed")
            log_operation(user, operation, target, "FAILURE", str(exc))
            raise
        opqueue.complete(record, "done")

    # ------------------------------------------------------------ session ops
    def login(self, username, password):
        try:
            auth.authenticate(username, password)
            session_id = session.register(username, self.max_clients, self.operation_timeout)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"session={session_id}")
        return session_id

    def logout(self, session_id):
        sess = self._require_session(session_id)
        session.unregister(session_id)
        log_operation(sess["username"], "LOGOUT", "-", "SUCCESS",
                      f"client_id={sess['client_id']}")

    # ------------------------------------------------------------- file ops
    def create_file(self, session_id, file_name, permission):
        sess = self._require_session(session_id)
        user, client_id = sess["username"], sess["client_id"]
        self._validate_name(file_name)
        file_id = f"{user}_{file_name}"
        with self._operation(user, client_id, "CREATE_FILE", file_id):
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
            now = _now()

            def add_entry(meta):
                if file_id in meta:
                    raise FSError("File already exists.")
                meta[file_id] = {"name": file_name, "owner": user, "permission": permission,
                                 "created": now, "modified": now, "size": 0, "replicas": []}

            self._update_meta(add_entry)
            holders = [s for s in STORAGE_SERVERS if storage.write_replica(s, user, file_id, "")]
            if not holders:
                self._update_meta(lambda meta: meta.pop(file_id, None))
                raise FSError("No storage server is available.")
            self._update_meta(
                lambda meta: meta[file_id].update(replicas=holders) if file_id in meta else None
            )
        log_operation(user, "CREATE_FILE", file_id, "SUCCESS",
                      f"permission={permission} replicas={','.join(holders)}")

    def read_file(self, session_id, file_name):
        sess = self._require_session(session_id)
        user = sess["username"]
        self._validate_name(file_name)
        try:
            meta = self._load_meta()
            file_id = self._find(user, file_name, meta)
            rec = meta[file_id]
            permissions.verify(user, rec["owner"], rec["permission"], "read", file_id)
            result = storage.reconcile(rec["owner"], file_id,
                                       rec.get("replicas") or STORAGE_SERVERS,
                                       rec.get("size"))
            if result["content"] is None:
                raise FSError("File data is unavailable on all storage servers.")
            if result["holders"] != rec.get("replicas"):
                holders = result["holders"]

                def apply_holders(m):
                    if file_id in m:
                        m[file_id]["replicas"] = holders

                self._update_meta(apply_holders)
        except FSError as exc:
            log_operation(user, "READ_FILE", file_name, "FAILURE", str(exc))
            raise
        log_operation(user, "READ_FILE", file_id, "SUCCESS",
                      f"owner={rec['owner']} repaired={','.join(result['repaired']) or '-'}")
        return result["content"]

    def write_file(self, session_id, file_name, content):
        sess = self._require_session(session_id)
        user, client_id = sess["username"], sess["client_id"]
        self._validate_name(file_name)
        with self._operation(user, client_id, "WRITE_FILE", file_name):
            meta = self._load_meta()
            file_id = self._find(user, file_name, meta)
            rec = meta[file_id]
            permissions.verify(user, rec["owner"], rec["permission"], "write", file_id)
            size = len(content.encode("utf-8"))
            if size > self.max_file_size:
                raise FSError(f"File exceeds the maximum size of {self.max_file_size // 1024}KB.")
            with self._file_lock(file_id):
                holders = [s for s in STORAGE_SERVERS
                           if storage.write_replica(s, rec["owner"], file_id, content)]
                if not holders:
                    raise FSError("No storage server is available.")
                self._update_meta(
                    lambda m: m[file_id].update(size=size, modified=_now(), replicas=holders)
                    if file_id in m else None
                )
        log_operation(user, "WRITE_FILE", file_id, "SUCCESS",
                      f"size={size} replicas={','.join(holders)}")

    def delete_file(self, session_id, file_name):
        sess = self._require_session(session_id)
        user, client_id = sess["username"], sess["client_id"]
        self._validate_name(file_name)
        with self._operation(user, client_id, "DELETE_FILE", file_name):
            meta = self._load_meta()
            file_id = self._find(user, file_name, meta)
            rec = meta[file_id]
            permissions.verify(user, rec["owner"], rec["permission"], "delete", file_id)
            with self._file_lock(file_id):
                for server in STORAGE_SERVERS:
                    storage.remove_replica(server, rec["owner"], file_id)
                self._update_meta(lambda m: m.pop(file_id, None))
        log_operation(user, "DELETE_FILE", file_id, "SUCCESS", f"owner={rec['owner']}")

    def search_files(self, session_id, keyword):
        sess = self._require_session(session_id)
        user = sess["username"]
        needle = str(keyword).lower()
        results = []
        meta = self._load_meta()
        for file_id in sorted(meta):
            rec = meta[file_id]
            if needle not in rec.get("name", "").lower():
                continue
            if not permissions.is_allowed(user, rec["owner"], rec["permission"], "read"):
                continue
            locations = [s for s in STORAGE_SERVERS
                         if storage.replica_state(s, rec["owner"], file_id) == "OK"]
            results.append({"file_id": file_id, "name": rec["name"], "owner": rec["owner"],
                            "permission": rec["permission"], "locations": locations})
        log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        sess = self._require_session(session_id)
        user = sess["username"]
        target = owner or user
        entries = []
        meta = self._load_meta()
        for file_id in sorted(meta):
            rec = meta[file_id]
            if rec.get("owner") != target:
                continue
            if target != user and not permissions.is_allowed(
                    user, rec["owner"], rec["permission"], "read"):
                continue
            distribution = {s: storage.replica_state(s, target, file_id) for s in STORAGE_SERVERS}
            entries.append({"file_id": file_id, "name": rec["name"], "owner": target,
                            "permission": rec["permission"], "size": rec.get("size", 0),
                            "distribution": distribution})
        log_operation(user, "LIST_FILES", target, "SUCCESS", f"files={len(entries)}")
        return entries

    # ---------------------------------------------------------- system ops
    def integrity_check(self):
        meta = self._load_meta()
        results, changes = [], {}
        for file_id in sorted(meta):
            rec = meta[file_id]
            owner = rec["owner"]
            res = storage.reconcile(owner, file_id, rec.get("replicas") or STORAGE_SERVERS,
                                    rec.get("size"))
            content = res["content"]
            size_ok = content is not None and len(content.encode("utf-8")) == rec.get("size")
            if content is None:
                status = "LOST"
            elif res["repaired"]:
                status = "REPAIRED"
            elif res["consistent"] and size_ok:
                status = "CONSISTENT"
            else:
                status = "INCONSISTENT"
            if res["holders"] != rec.get("replicas"):
                changes[file_id] = res["holders"]
            results.append({"file_id": file_id, "owner": owner, "status": status,
                            "states": res["states"], "repaired": res["repaired"],
                            "size_ok": size_ok, "degraded": res["degraded"]})
        if changes:
            def apply_changes(m):
                for fid, holders in changes.items():
                    if fid in m:
                        m[fid]["replicas"] = holders

            self._update_meta(apply_changes)
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    def status(self):
        meta = self._load_meta()
        files = {}
        counts = {s: 0 for s in STORAGE_SERVERS}
        for file_id in sorted(meta):
            rec = meta[file_id]
            replicas = {s: storage.replica_state(s, rec["owner"], file_id)
                        for s in STORAGE_SERVERS}
            for server, state in replicas.items():
                if state == "OK":
                    counts[server] += 1
            files[file_id] = {"owner": rec["owner"], "replicas": replicas}
        servers = {s: {"status": storage.server_status(s), "files": counts[s]}
                   for s in STORAGE_SERVERS}
        return {"clients": session.list_sessions(), "max_clients": self.max_clients,
                "servers": servers, "files": files}

    def config_info(self):
        return dict(self.system_config)

    def init_system(self):
        ensure_layout()

    def cleanup(self):
        self._update_meta(lambda meta: meta.clear())
        _clear_directory(SERVERS_DIR)
        _clear_directory(CLIENTS_DIR)
        _clear_directory(LOGS_DIR)
        ensure_layout()
