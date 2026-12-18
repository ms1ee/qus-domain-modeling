"""Proxy server: authentication, sessions, permissions, locking, replication and recovery."""
import os
import shutil
import time

from distributed_fs import auth, metadata, oplog, opqueue, paths, permissions, settings
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster, sha256_text

BUSY_MESSAGE = "File is being written by another process. Please retry later."
READ_WAIT_SECONDS = 0.5


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        paths.ensure_base_dirs()
        settings.ensure_default_config()
        self.system_config = settings.load_system_config()
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(paths.SERVERS_DIR, self.system_config["storage_servers"])
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)

    # ----- helpers -----

    def _session(self, session_id):
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            raise FSError("Not logged in. Use: login <username> <password>")
        return session

    def _resolve(self, user, file_name, op, index):
        """Pick the current user's file of that name, else another user's accessible file."""
        own = metadata.identifier(user, file_name)
        candidates = []
        if own in index:
            candidates.append(own)
        others = sorted(
            i for i, m in index.items() if m.get("file_name") == file_name and i != own
        )
        candidates.extend(others)
        if not candidates:
            raise FSError("File not found.")
        for ident in candidates:
            meta = index[ident]
            if permissions.can_access(user, meta["owner"], meta["permission"], op):
                return ident
        return candidates[0]

    def _locate(self, user, file_name, op):
        index = metadata.snapshot()
        ident = self._resolve(user, file_name, op, index)
        meta = index[ident]
        permissions.authorize(user, meta["owner"], meta["permission"], op, ident)
        return ident, meta

    def _file_lock(self, ident, shared=False):
        return FileLock(metadata.lock_path(ident), stale_after=self.timeout, shared=shared)

    # ----- system -----

    def initialize(self):
        paths.ensure_base_dirs()
        settings.ensure_default_config()

    def status(self, session_id=None):
        sessions = self.sessions.active()
        index = metadata.snapshot()
        files = {}
        for ident, meta in sorted(index.items()):
            files[ident] = self.storage.replica_state(meta["owner"], ident, meta["checksum"])
        return {
            "active_sessions": sessions,
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.health(),
            "files": files,
        }

    def cleanup(self, session_id=None):
        """Delete user data (contents of servers/, clients/, logs/) and the file records.

        config/system.json and config/users.json are preserved.
        """
        for base in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for entry in os.listdir(base):
                path = os.path.join(base, entry)
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        with metadata.transaction(self.timeout) as index:
            index.clear()
        paths.ensure_base_dirs()
        oplog.log("system", "CLEANUP", "-", "SUCCESS")

    # ----- sessions -----

    def login(self, username, password, client_id):
        ok, message = auth.authenticate(username, password)
        if not ok:
            oplog.log(username, "LOGIN_FAILED", "-", "FAILURE", message)
            raise FSError(message)
        try:
            session_id = self.sessions.login(username, client_id, os.getpid())
        except FSError as exc:
            oplog.log(username, "LOGIN_FAILED", "-", "FAILURE", str(exc))
            raise
        oplog.log(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id} session={session_id}")
        return session_id

    def logout(self, session_id):
        session = self._session(session_id)
        self.sessions.logout(session_id)
        oplog.log(session["username"], "LOGOUT", "-", "SUCCESS", f"client={session['client_id']}")

    # ----- file operations -----

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        metadata.validate_file_name(file_name)
        level = (permission or "").lower()
        if not permissions.is_valid_level(level):
            raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
        ident = metadata.identifier(user, file_name)
        with metadata.transaction(self.timeout) as index:
            if ident in index:
                raise FSError("File already exists.")
            written = self.storage.write(user, ident, "")
            if not written:
                raise FSError("No storage server is available.")
            now = _now()
            index[ident] = {
                "owner": user,
                "file_name": file_name,
                "permission": level,
                "created": now,
                "modified": now,
                "size": 0,
                "checksum": sha256_text(""),
                "replicas": written,
            }
        oplog.log(user, "CREATE_FILE", file_name, "SUCCESS", f"permission={level} replicas={','.join(written)}")
        return ident

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        ident, meta = self._locate(user, file_name, "read")
        lock = self._file_lock(ident, shared=True)
        if not lock.acquire(wait=READ_WAIT_SECONDS):
            raise FSError(BUSY_MESSAGE)
        record = opqueue.enqueue(ident, session["client_id"], "READ", self.timeout)
        status = "failed"
        try:
            content = self.storage.read(meta["owner"], ident, meta["checksum"])
            if content is None:
                raise FSError("File data is unavailable on all storage servers.")
            recovered = self.storage.repair(meta["owner"], ident, meta["checksum"])
            if recovered:
                oplog.log(user, "RECOVER_REPLICA", file_name, "SUCCESS", f"restored={','.join(recovered)}")
            status = "done"
        finally:
            opqueue.complete(ident, record["id"], status, self.timeout)
            lock.release()
        oplog.log(user, "READ_FILE", file_name, "SUCCESS")
        return content

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        if len(content.encode("utf-8")) > self.max_file_size:
            raise FSError("File content exceeds the 500KB limit.")
        ident, meta = self._locate(user, file_name, "write")
        lock = self._file_lock(ident)
        if not lock.acquire(wait=0):
            raise FSError(BUSY_MESSAGE)
        record = opqueue.enqueue(ident, session["client_id"], "WRITE", self.timeout)
        status = "failed"
        written = []
        try:
            written = self.storage.write(meta["owner"], ident, content)
            if not written:
                raise FSError("No storage server is available.")
            with metadata.transaction(self.timeout) as index:
                if ident in index:
                    index[ident].update(
                        size=len(content.encode("utf-8")),
                        checksum=sha256_text(content),
                        replicas=written,
                        modified=_now(),
                    )
            status = "done"
        finally:
            opqueue.complete(ident, record["id"], status, self.timeout)
            lock.release()
        oplog.log(user, "WRITE_FILE", file_name, "SUCCESS", f"replicas={','.join(written)}")

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        ident, meta = self._locate(user, file_name, "delete")
        lock = self._file_lock(ident)
        if not lock.acquire(wait=0):
            raise FSError(BUSY_MESSAGE)
        record = opqueue.enqueue(ident, session["client_id"], "DELETE", self.timeout)
        status = "failed"
        try:
            self.storage.delete(meta["owner"], ident)
            with metadata.transaction(self.timeout) as index:
                index.pop(ident, None)
            status = "done"
        finally:
            opqueue.complete(ident, record["id"], status, self.timeout)
            lock.release()
        oplog.log(user, "DELETE_FILE", file_name, "SUCCESS")

    def search(self, session_id, keyword):
        user = self._session(session_id)["username"]
        index = metadata.snapshot()
        needle = (keyword or "").lower()
        results = []
        for name in self.storage.server_names:
            for owner, ident in self.storage.list_replicas(name):
                meta = index.get(ident)
                if meta is None or needle not in meta["file_name"].lower():
                    continue
                if not permissions.can_access(user, meta["owner"], meta["permission"], "read"):
                    continue
                results.append({
                    "location": name,
                    "identifier": ident,
                    "file_name": meta["file_name"],
                    "owner": meta["owner"],
                })
        results.sort(key=lambda r: (r["file_name"], r["location"]))
        oplog.log(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        user = self._session(session_id)["username"]
        index = metadata.snapshot()
        files = []
        for ident, meta in sorted(index.items()):
            if owner and meta["owner"] != owner:
                continue
            if not permissions.can_access(user, meta["owner"], meta["permission"], "read"):
                continue
            files.append({
                "identifier": ident,
                "file_name": meta["file_name"],
                "owner": meta["owner"],
                "permission": meta["permission"],
                "size": meta["size"],
                "replicas": self.storage.replica_state(meta["owner"], ident, meta["checksum"]),
            })
        oplog.log(user, "LIST_FILES", owner or "-", "SUCCESS", f"files={len(files)}")
        return files

    def integrity_check(self, session_id):
        user = self._session(session_id)["username"]
        index = metadata.snapshot()
        report = []
        for ident, meta in sorted(index.items()):
            if not permissions.can_access(user, meta["owner"], meta["permission"], "read"):
                continue
            repaired = self.storage.repair(meta["owner"], ident, meta["checksum"])
            states = self.storage.replica_state(meta["owner"], ident, meta["checksum"])
            if repaired:
                oplog.log(user, "RECOVER_REPLICA", meta["file_name"], "SUCCESS", f"restored={','.join(repaired)}")
            report.append({
                "file_name": meta["file_name"],
                "identifier": ident,
                "replicas": states,
                "repaired": repaired,
                "consistent": all(v == "OK" for v in states.values()),
            })
        oplog.log(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(report)}")
        return report

    # ----- client-facing read (used by Client on cache miss) -----

    def read_content(self, session_id, file_name):
        return self.read_file(session_id, file_name)
