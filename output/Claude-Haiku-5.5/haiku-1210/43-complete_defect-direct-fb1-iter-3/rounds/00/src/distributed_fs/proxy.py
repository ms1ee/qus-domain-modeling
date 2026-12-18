"""Proxy tier: authentication, permission checks, concurrency control,
file operations, redundancy management and system administration."""
import os
import shutil
import time
from contextlib import contextmanager

from .auth import authenticate
from .config import (CLIENTS_DIR, LOGS_DIR, MAX_FILE_BYTES, PERMISSION_LEVELS,
                     SERVERS_DIR, TEMP_DIR, FSError, ensure_default_config,
                     load_system_config, write_json)
from .locks import FileLock
from .logger import log_operation
from .permissions import PermissionStore, check_permission, verify_access
from .session import SessionManager
from .storage import StorageManager

BUSY_MESSAGE = "File is being written by another process, please retry later."
INVALID_NAME_CHARS = set('/\\:*?"<>|')


def _validate_name(name):
    if (not name or name.strip() != name or name in (".", "..")
            or name.startswith(".")
            or any(c in INVALID_NAME_CHARS for c in name)):
        raise FSError("Invalid file name.")


class Proxy:
    def __init__(self):
        ensure_default_config()
        self.system_config = load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.sessions = SessionManager(self.system_config["max_clients"],
                                       self.timeout)
        self.storage = StorageManager(self.system_config["storage_servers"],
                                      self.timeout)
        self.perms = PermissionStore(self.timeout)

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------
    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        info = self.sessions.get(session_id)
        if info is None:
            raise FSError("Session is no longer valid. Please login again.")
        return info

    @contextmanager
    def _queued(self, session, operation, target):
        """Record an operation in the temp/ operation queue."""
        path = os.path.join(
            TEMP_DIR,
            f"op_{time.time_ns()}_{session['client_id']}_{operation}.json")
        record = {
            "client_id": session["client_id"],
            "username": session["username"],
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "status": "pending",
        }
        write_json(path, record)
        try:
            yield
        except Exception as exc:
            record["status"] = "failed"
            write_json(path, record)
            log_operation(session["username"], operation, target,
                          "FAILED", str(exc))
            raise
        record["status"] = "completed"
        write_json(path, record)

    @contextmanager
    def _write_lock(self, file_id):
        lock = FileLock(f"file:{file_id}", timeout=self.timeout)
        if not lock.acquire(wait=False):
            raise FSError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    @staticmethod
    def _resolve(metas, file_name, username):
        own = metas.get(f"{username}_{file_name}")
        if own is not None:
            return own
        candidates = sorted(fid for fid, m in metas.items()
                            if m.get("name") == file_name)
        return metas[candidates[0]] if candidates else None

    def _authorize(self, session, file_name, operation):
        metas = self.storage.load_metadata()
        meta = self._resolve(metas, file_name, session["username"])
        if meta is None:
            raise FSError("File not found.")
        level = self.perms.get(meta["file_id"])
        if not verify_access(session["username"], meta["owner"],
                             meta["file_id"], level, operation):
            raise FSError("Permission denied.")
        return meta, level

    # ------------------------------------------------------------------
    # system administration
    # ------------------------------------------------------------------
    def init_system(self):
        ensure_default_config()
        return "System initialized."

    def cleanup(self):
        for root in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
            if not os.path.isdir(root):
                continue
            for name in os.listdir(root):
                path = os.path.join(root, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        ensure_default_config()
        log_operation("system", "CLEANUP", "-", "SUCCESS", "user data removed")
        return "System cleaned up."

    # ------------------------------------------------------------------
    # sessions
    # ------------------------------------------------------------------
    def login(self, username, password):
        try:
            authenticate(username, password)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        try:
            session_id, client_id = self.sessions.login(username)
        except FSError as exc:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                      f"client_id={client_id}")
        return session_id

    def get_session(self, session_id):
        return self._session(session_id)

    def logout(self, session_id):
        info = self.sessions.logout(session_id) if session_id else None
        if info is not None:
            log_operation(info["username"], "LOGOUT", "-", "SUCCESS",
                          f"client_id={info['client_id']}")
        return "Logged out."

    # ------------------------------------------------------------------
    # file operations
    # ------------------------------------------------------------------
    def authorize(self, session_id, file_name, operation):
        """Check permission for an operation and return file information."""
        session = self._session(session_id)
        if operation not in ("read", "write", "delete"):
            raise FSError("Unknown operation.")
        meta, level = self._authorize(session, file_name, operation)
        return {
            "file_id": meta["file_id"],
            "owner": meta["owner"],
            "name": meta["name"],
            "checksum": meta["checksum"],
            "permission": level,
        }

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        _validate_name(file_name)
        if permission not in PERMISSION_LEVELS:
            raise FSError("Invalid permission level. Use one of: "
                          "full, writable, readonly, private.")
        user = session["username"]
        file_id = f"{user}_{file_name}"
        with self._queued(session, "CREATE_FILE", file_name):
            with self._write_lock(file_id):
                with self.storage.metadata_lock():
                    metas = self.storage.load_metadata()
                    if file_id in metas:
                        raise FSError("File already exists.")
                    metas[file_id] = self.storage.create_file(
                        user, file_id, file_name)
                    self.storage.save_metadata(metas)
                    self.perms.set(file_id, permission)
            log_operation(user, "CREATE_FILE", file_name, "SUCCESS",
                          f"file_id={file_id}; permission={permission}")
        return "File created successfully."

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        with self._queued(session, "READ_FILE", file_name):
            meta, _ = self._authorize(session, file_name, "read")
            content = self.storage.read_text(meta["file_id"])
            log_operation(session["username"], "READ_FILE", file_name,
                          "SUCCESS", f"file_id={meta['file_id']}")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        if not isinstance(content, str):
            raise FSError("Content must be text.")
        data = content.encode("utf-8")
        limit = int(self.system_config.get("max_file_bytes", MAX_FILE_BYTES))
        if len(data) > limit:
            raise FSError("File exceeds the 500KB size limit.")
        with self._queued(session, "WRITE_FILE", file_name):
            meta, _ = self._authorize(session, file_name, "write")
            file_id = meta["file_id"]
            with self._write_lock(file_id):
                with self.storage.metadata_lock():
                    metas = self.storage.load_metadata()
                    current = metas.get(file_id)
                    if current is None:
                        raise FSError("File not found.")
                    self.storage.write_replicas(current, data)
                    metas[file_id] = current
                    self.storage.save_metadata(metas)
            log_operation(session["username"], "WRITE_FILE", file_name,
                          "SUCCESS", f"file_id={file_id}; size={len(data)}")
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        with self._queued(session, "DELETE_FILE", file_name):
            meta, _ = self._authorize(session, file_name, "delete")
            file_id = meta["file_id"]
            with self._write_lock(file_id):
                with self.storage.metadata_lock():
                    metas = self.storage.load_metadata()
                    current = metas.pop(file_id, None)
                    if current is None:
                        raise FSError("File not found.")
                    self.storage.delete_replicas(current)
                    self.storage.save_metadata(metas)
                    self.perms.remove(file_id)
            log_operation(session["username"], "DELETE_FILE", file_name,
                          "SUCCESS", f"file_id={file_id}")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        kw = keyword.lower()
        metas = self.storage.load_metadata()
        results = []
        for fid in sorted(metas):
            m = metas[fid]
            if kw not in m["name"].lower():
                continue
            level = self.perms.get(fid)
            if not check_permission(user, m["owner"], level, "read"):
                continue
            results.append({
                "file_id": fid,
                "name": m["name"],
                "owner": m["owner"],
                "permission": level,
                "locations": self.storage.replica_states(m),
            })
        log_operation(user, "SEARCH_FILE", keyword, "SUCCESS",
                      f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        owner = owner or user
        metas = self.storage.load_metadata()
        result = []
        for fid in sorted(metas):
            m = metas[fid]
            if m["owner"] != owner:
                continue
            level = self.perms.get(fid)
            if not check_permission(user, m["owner"], level, "read"):
                continue
            result.append({
                "file_id": fid,
                "name": m["name"],
                "owner": m["owner"],
                "permission": level,
                "size": m["size"],
                "replicas": self.storage.replica_states(m),
            })
        log_operation(user, "LIST_FILES", owner, "SUCCESS",
                      f"files={len(result)}")
        return result

    # ------------------------------------------------------------------
    # integrity and status
    # ------------------------------------------------------------------
    def integrity_check(self, session_id):
        session = self._session(session_id)
        report = []
        with self.storage.metadata_lock():
            metas = self.storage.load_metadata()
            for fid in sorted(metas):
                meta = metas[fid]
                repaired, states = self.storage.repair(meta)
                ok = [s for s, st in states.items() if st == "OK"]
                if len(ok) == len(states):
                    status = "REPAIRED" if repaired else "CONSISTENT"
                elif ok:
                    status = "DEGRADED"
                else:
                    status = "UNRECOVERABLE"
                report.append({
                    "file_id": fid,
                    "name": meta["name"],
                    "owner": meta["owner"],
                    "replicas": states,
                    "repaired": repaired,
                    "status": status,
                })
        log_operation(session["username"], "INTEGRITY_CHECK", "-", "SUCCESS",
                      f"files={len(report)}")
        return report

    def system_status(self, session_id):
        self._session(session_id)
        metas = self.storage.load_metadata()
        files = []
        distribution = {s: [] for s in self.storage.server_names}
        for fid in sorted(metas):
            m = metas[fid]
            states = self.storage.replica_states(m)
            files.append({"file_id": fid, "owner": m["owner"],
                          "name": m["name"], "replicas": states})
            for server, st in states.items():
                if st == "OK":
                    distribution.setdefault(server, []).append(fid)
        return {
            "active_clients": self.sessions.active(),
            "storage_servers": self.storage.server_status(),
            "files": files,
            "distribution": distribution,
        }
