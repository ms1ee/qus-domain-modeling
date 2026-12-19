"""Proxy server: the single entry point used by clients to reach storage."""

import os
import re
import shutil

from distributed_fs import logger, op_queue, permissions, session_manager, settings
from distributed_fs.locks import FileLock, LockError
from distributed_fs.session_manager import SessionError
from distributed_fs.settings import checksum_bytes
from distributed_fs.storage import StorageCluster, StorageError

BUSY_MESSAGE = "File is being written by another process, please retry later."
NOT_LOGGED_IN = "Not logged in. Use: login <username> <password>"


class ProxyError(Exception):
    """Error reported to the user."""


class Proxy:
    def __init__(self):
        settings.ensure_default_configs()
        self.system_config = settings.load_system_config()
        self.max_clients = int(self.system_config.get("max_clients", 3))
        self.operation_timeout = int(self.system_config.get("operation_timeout", 30))
        self.max_file_size = int(self.system_config.get("max_file_size", settings.MAX_FILE_BYTES))
        self.storage = StorageCluster(self.system_config.get("storage_servers") or settings.SERVER_NAMES)

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        session = session_manager.get_session(session_id) if session_id else None
        if session is None:
            raise ProxyError(NOT_LOGGED_IN)
        return session

    def _load_index(self):
        data = settings.load_json(settings.PERMISSIONS_FILE, {"files": {}})
        files = data.get("files", {}) if isinstance(data, dict) else {}
        return files if isinstance(files, dict) else {}

    def _save_index(self, files):
        settings.save_json(settings.PERMISSIONS_FILE, {"files": files})

    def _update_index(self, mutate):
        """Run mutate(files) under the metadata lock and persist the result."""
        try:
            with FileLock("metadata", timeout=self.operation_timeout, wait=5.0):
                files = self._load_index()
                result = mutate(files)
                self._save_index(files)
                return result
        except LockError as exc:
            raise ProxyError("System busy, please retry later.") from exc

    def _set_fields(self, file_id, fields):
        def mutate(files):
            if file_id in files:
                files[file_id].update(fields)
        self._update_index(mutate)

    def _file_lock(self, file_id):
        return FileLock(f"file_{file_id}", timeout=self.operation_timeout, wait=0.0)

    def _resolve(self, user, name):
        """Current user's file of that name first, otherwise another user's file."""
        files = self._load_index()
        own_id = f"{user}_{name}"
        if own_id in files:
            return own_id, files[own_id]
        for fid, meta in sorted(files.items()):
            if meta.get("name") == name:
                return fid, meta
        raise ProxyError("File not found.")

    def _authorize(self, user, file_id, meta, operation):
        if not permissions.verify(user, meta["owner"], meta["level"], operation, file_id):
            raise ProxyError("Permission denied.")

    def _store_content(self, owner, file_id, data):
        try:
            return self.storage.write_replicas(owner, file_id, data)
        except StorageError as exc:
            raise ProxyError(str(exc)) from exc

    def _read_content(self, file_id, meta):
        old = sorted(meta.get("replicas", []))
        try:
            data, replicas = self.storage.read_verified(meta["owner"], file_id, meta["checksum"])
        except StorageError as exc:
            logger.log_operation(meta["owner"], "READ_FILE", file_id, meta["level"], "FAILED", str(exc))
            raise ProxyError(str(exc)) from exc
        if sorted(replicas) != old:
            try:
                self._set_fields(file_id, {"replicas": sorted(replicas)})
            except ProxyError:
                pass
        return data

    # --------------------------------------------------------------- sessions
    def login(self, username, password):
        try:
            sid, _client_id = session_manager.open_session(
                username, password, self.max_clients, self.operation_timeout)
        except SessionError as exc:
            raise ProxyError(str(exc)) from exc
        return sid

    def logout(self, session_id):
        self._session(session_id)
        try:
            session_manager.close_session(session_id)
        except SessionError as exc:
            raise ProxyError(str(exc)) from exc

    def session_info(self, session_id):
        return self._session(session_id)

    # ------------------------------------------------------------------ files
    def create_file(self, session_id, name, level=settings.DEFAULT_PERMISSION):
        session = self._session(session_id)
        user, client_id = session["username"], session["client_id"]
        if not settings.is_valid_name(name):
            raise ProxyError("Invalid file name.")
        if level not in settings.PERMISSION_LEVELS:
            raise ProxyError("Invalid permission. Use one of: full, writable, readonly, private.")
        op_queue.enqueue(client_id, "CREATE_FILE", name)
        file_id = f"{user}_{name}"
        lock = self._file_lock(file_id)
        if not lock.try_acquire():
            raise ProxyError(BUSY_MESSAGE)
        try:
            if file_id in self._load_index():
                raise ProxyError("File already exists.")
            data = b""
            replicas = self._store_content(user, file_id, data)
            now = settings.now_iso()
            meta = {
                "file_id": file_id,
                "name": name,
                "owner": user,
                "level": level,
                "created_at": now,
                "modified_at": now,
                "size": len(data),
                "checksum": checksum_bytes(data),
                "replicas": sorted(replicas),
            }

            def mutate(files):
                if file_id in files:
                    raise ProxyError("File already exists.")
                files[file_id] = meta

            self._update_index(mutate)
        finally:
            lock.release()
        logger.log_operation(user, "CREATE_FILE", file_id, level, "SUCCESS")

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user, client_id = session["username"], session["client_id"]
        op_queue.enqueue(client_id, "READ_FILE", file_name)
        file_id, meta = self._resolve(user, file_name)
        self._authorize(user, file_id, meta, "read")
        data = self._read_content(file_id, meta)
        logger.log_operation(user, "READ_FILE", file_id, meta["level"], "SUCCESS")
        return data.decode("utf-8", errors="replace")

    def file_checksum(self, session_id, file_name):
        """Cheap freshness/permission check used by client caches."""
        session = self._session(session_id)
        user = session["username"]
        file_id, meta = self._resolve(user, file_name)
        self._authorize(user, file_id, meta, "read")
        return meta["checksum"]

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user, client_id = session["username"], session["client_id"]
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise ProxyError("File exceeds the 500KB size limit.")
        op_queue.enqueue(client_id, "WRITE_FILE", file_name)
        file_id, meta = self._resolve(user, file_name)
        self._authorize(user, file_id, meta, "write")
        lock = self._file_lock(file_id)
        if not lock.try_acquire():
            raise ProxyError(BUSY_MESSAGE)
        try:
            checksum = checksum_bytes(data)
            replicas = self._store_content(meta["owner"], file_id, data)
            self._set_fields(file_id, {
                "size": len(data),
                "checksum": checksum,
                "replicas": sorted(replicas),
                "modified_at": settings.now_iso(),
            })
        finally:
            lock.release()
        logger.log_operation(user, "WRITE_FILE", file_id, meta["level"], "SUCCESS")
        return checksum

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user, client_id = session["username"], session["client_id"]
        op_queue.enqueue(client_id, "DELETE_FILE", file_name)
        file_id, meta = self._resolve(user, file_name)
        self._authorize(user, file_id, meta, "delete")
        lock = self._file_lock(file_id)
        if not lock.try_acquire():
            raise ProxyError(BUSY_MESSAGE)
        try:
            self.storage.delete_replicas(meta["owner"], file_id)

            def mutate(files):
                files.pop(file_id, None)

            self._update_index(mutate)
        finally:
            lock.release()
        logger.log_operation(user, "DELETE_FILE", file_id, meta["level"], "SUCCESS")

    def search(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        kw = keyword.lower()
        results = []
        for fid, meta in sorted(self._load_index().items()):
            if kw not in meta.get("name", "").lower():
                continue
            if not permissions.check_access(user, meta["owner"], meta["level"], "read"):
                continue
            locations = [srv for srv in self.storage.server_names
                         if os.path.isfile(self.storage.replica_path(srv, meta["owner"], fid))]
            results.append({
                "file_id": fid,
                "name": meta["name"],
                "owner": meta["owner"],
                "level": meta["level"],
                "locations": locations,
            })
        logger.log_operation(user, "SEARCH_FILE", keyword, "-", "SUCCESS", f"{len(results)} matches")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target_owner = owner or user
        result = []
        for fid, meta in sorted(self._load_index().items()):
            if meta.get("owner") != target_owner:
                continue
            if not permissions.check_access(user, meta["owner"], meta["level"], "read"):
                continue
            states = self.storage.replica_states(meta["owner"], fid, meta["checksum"])
            result.append({
                "name": meta["name"],
                "file_id": fid,
                "owner": meta["owner"],
                "level": meta["level"],
                "size": meta.get("size", 0),
                "replicas": states,
            })
        return result

    # --------------------------------------------------------- system level
    def integrity_check(self):
        lines = []
        files = self._load_index()
        for fid, meta in sorted(files.items()):
            owner, checksum = meta["owner"], meta["checksum"]
            before = self.storage.replica_states(owner, fid, checksum)
            if all(v == "OK" for v in before.values()):
                states, verdict = before, "CONSISTENT"
            else:
                states = self.storage.repair(owner, fid, checksum)
                oks = [v for v in states.values() if v == "OK"]
                if len(oks) == len(states):
                    verdict = "RECOVERED"
                elif oks:
                    verdict = "DEGRADED"
                else:
                    verdict = "LOST"
            replicas = sorted(s for s, v in states.items() if v == "OK")
            if replicas != sorted(meta.get("replicas", [])):
                try:
                    self._set_fields(fid, {"replicas": replicas})
                except ProxyError:
                    pass
            detail = " ".join(f"{s}={v}" for s, v in states.items())
            lines.append(f"{fid} (owner: {owner}): {detail} -> {verdict}")
        logger.log_operation("SYSTEM", "INTEGRITY_CHECK", "-", "-", "SUCCESS", f"{len(files)} files")
        return lines

    def status(self):
        files = self._load_index()
        return {
            "active_clients": session_manager.active_sessions(),
            "servers": self.storage.health(),
            "file_count": len(files),
            "distribution": {fid: sorted(m.get("replicas", [])) for fid, m in sorted(files.items())},
        }

    def cleanup_system(self):
        """Delete user data: contents of servers/, clients/, logs/ and the file index."""
        for directory in (settings.SERVERS_DIR, settings.CLIENTS_DIR, settings.LOGS_DIR):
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
        settings.save_json(settings.PERMISSIONS_FILE, {"files": {}})
        settings.ensure_dirs()
