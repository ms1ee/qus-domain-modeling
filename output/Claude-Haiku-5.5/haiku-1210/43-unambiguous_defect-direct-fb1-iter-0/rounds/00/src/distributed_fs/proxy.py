"""Proxy server: sessions, permission checks, locking and storage coordination."""
import hashlib
import os

from distributed_fs import config_store, op_queue, permissions
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.paths import TEMP_DIR, ensure_layout, is_valid_name
from distributed_fs.session import SessionStore
from distributed_fs.storage import StorageCluster


class Proxy:
    """Central coordinator used by every client process."""

    def __init__(self):
        ensure_layout()
        config_store.ensure_config()
        self.system_config = config_store.load_system_config()
        self.storage = StorageCluster(
            self.system_config["storage_servers"], self.system_config["replicas"]
        )
        self.sessions = SessionStore(
            self.system_config["max_clients"], self.system_config["operation_timeout"]
        )
        self.operation_timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _check_name(name):
        if not is_valid_name(name):
            raise FSError(
                "Invalid file name. Use letters, digits, '.', '_' or '-' (max 64 characters)."
            )

    def _session(self, session_id):
        record = self.sessions.get(session_id) if session_id else None
        if record is None:
            raise FSError("Not logged in. Please login first.")
        return record

    def _file_lock(self, file_id):
        return FileLock(
            os.path.join(TEMP_DIR, file_id + ".lock"),
            stale_after=self.operation_timeout,
            wait=0.0,
            busy_message="File is being written by another process, please retry later.",
        )

    def _resolve(self, username, file_name):
        """Resolve a file name to (owner, file_id): own file first, then other users'."""
        own_id = "%s_%s" % (username, file_name)
        if self.storage.file_exists(username, own_id):
            return username, own_id
        for owner, file_id, name in self.storage.scan_files():
            if name == file_name:
                return owner, file_id
        raise FSError("File not found: %s" % file_name)

    def _require(self, username, owner, file_id, operation, op_name):
        if not permissions.check_access(username, owner, file_id, operation):
            log_operation(username, op_name, file_id, "DENIED", "Permission denied.")
            raise FSError("Permission denied.")

    def _fail(self, username, op_name, target, message):
        log_operation(username, op_name, target, "FAILURE", message)
        raise FSError(message)

    def _mutate(self, record, operation, target, action):
        """Run a mutating operation while recording it in the operation queue."""
        queue_path = op_queue.enqueue(record["client_id"], operation, target)
        try:
            result = action()
        except Exception as exc:
            op_queue.mark_done(queue_path, "FAILED: %s" % exc)
            raise
        op_queue.mark_done(queue_path, "DONE")
        return result

    # ----------------------------------------------------------------- sessions
    def login(self, username, password):
        """Authenticate and register a session; returns the session ID."""
        if not config_store.authenticate(username, password):
            log_operation(username, "LOGIN_FAILED", "-", "FAILURE", "invalid username or password")
            raise FSError("Invalid username or password.")
        try:
            record = self.sessions.register(username)
        except FSError as exc:
            log_operation(username, "LOGIN_REJECTED", "-", "FAILURE", str(exc))
            raise
        log_operation(username, "LOGIN_SUCCESS", record["client_id"], "SUCCESS",
                      "session=" + record["session_id"])
        return record["session_id"]

    def logout(self, session_id):
        record = self._session(session_id)
        self.sessions.unregister(session_id)
        log_operation(record["username"], "LOGOUT", record["client_id"], "SUCCESS", "")

    # -------------------------------------------------------------------- files
    def create_file(self, session_id, file_name, permission):
        record = self._session(session_id)
        username = record["username"]
        self._check_name(file_name)
        level = permissions.normalize_level(permission)
        file_id = "%s_%s" % (username, file_name)

        def action():
            with self._file_lock(file_id):
                if self.storage.file_exists(username, file_id):
                    self._fail(username, "CREATE_FILE", file_id, "File already exists.")
                self.storage.write_replicas(username, file_id, b"")
                permissions.set_level(file_id, level)
            log_operation(username, "CREATE_FILE", file_id, "SUCCESS", "permission=" + level)

        self._mutate(record, "CREATE_FILE", file_id, action)
        return file_id

    def read_file(self, session_id, file_name):
        record = self._session(session_id)
        username = record["username"]
        self._check_name(file_name)
        owner, file_id = self._resolve(username, file_name)
        self._require(username, owner, file_id, "read", "READ_FILE")
        content = self.storage.read_text(owner, file_id)
        log_operation(username, "READ_FILE", file_id, "SUCCESS",
                      "bytes=%d" % len(content.encode("utf-8")))
        return content

    def write_file(self, session_id, file_name, content):
        record = self._session(session_id)
        username = record["username"]
        self._check_name(file_name)
        owner, file_id = self._resolve(username, file_name)
        self._require(username, owner, file_id, "write", "WRITE_FILE")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            self._fail(username, "WRITE_FILE", file_id, "File exceeds the 500KB limit.")

        def action():
            with self._file_lock(file_id):
                self.storage.write_replicas(owner, file_id, data)
            log_operation(username, "WRITE_FILE", file_id, "SUCCESS", "size=%d" % len(data))

        self._mutate(record, "WRITE_FILE", file_id, action)

    def delete_file(self, session_id, file_name):
        record = self._session(session_id)
        username = record["username"]
        self._check_name(file_name)
        owner, file_id = self._resolve(username, file_name)
        self._require(username, owner, file_id, "delete", "DELETE_FILE")

        def action():
            with self._file_lock(file_id):
                self.storage.delete_replicas(owner, file_id)
                permissions.remove_level(file_id)
            log_operation(username, "DELETE_FILE", file_id, "SUCCESS", "")

        self._mutate(record, "DELETE_FILE", file_id, action)

    def search_files(self, session_id, keyword):
        record = self._session(session_id)
        username = record["username"]
        kw = str(keyword).lower()
        results = []
        for owner, file_id, name in self.storage.scan_files():
            if kw in name.lower():
                results.append({
                    "name": name,
                    "owner": owner,
                    "file_id": file_id,
                    "permission": permissions.get_level(file_id),
                    "locations": self.storage.locations(owner, file_id),
                })
        log_operation(username, "SEARCH_FILE", keyword, "SUCCESS", "matches=%d" % len(results))
        return results

    def list_files(self, session_id, owner=None):
        record = self._session(session_id)
        username = record["username"]
        owner = owner or username
        if not is_valid_name(owner):
            raise FSError("Invalid user name.")
        rows = []
        for o, file_id, name in self.storage.scan_files():
            if o != owner:
                continue
            rows.append({
                "name": name,
                "owner": o,
                "file_id": file_id,
                "permission": permissions.get_level(file_id),
                "size": self.storage.size(o, file_id),
                "replicas": self.storage.replica_status(o, file_id),
            })
        log_operation(username, "LIST_FILES", owner, "SUCCESS", "count=%d" % len(rows))
        return rows

    # -------------------------------------------------------- integrity & status
    def integrity_check(self):
        """Verify existence and content of every replica; repair when possible."""
        report = []
        for owner, file_id, name in self.storage.scan_files():
            before = self.storage.replica_status(owner, file_id)
            copies = self.storage.copies(owner, file_id)
            digests = set(hashlib.sha256(d).hexdigest() for d in copies.values())
            mismatch = len(digests) > 1
            missing = "MISSING" in before.values()
            unavailable = "UNAVAILABLE" in before.values()
            if not copies:
                action = "LOST (no intact copy)"
            elif mismatch or missing:
                try:
                    repaired = self.storage.recover(owner, file_id)
                    action = "REPAIRED (%s)" % (", ".join(repaired) or "none")
                except FSError as exc:
                    action = "FAILED (%s)" % exc
            elif unavailable:
                action = "DEGRADED (storage server offline)"
            else:
                action = "CONSISTENT"
            after = self.storage.replica_status(owner, file_id)
            post_copies = self.storage.copies(owner, file_id)
            post_digests = set(hashlib.sha256(d).hexdigest() for d in post_copies.values())
            consistent = (
                all(s == "OK" for s in after.values())
                and len(post_digests) == 1
            )
            report.append({
                "file_id": file_id,
                "owner": owner,
                "name": name,
                "replicas": after,
                "action": action,
                "consistent": consistent,
            })
        log_operation("system", "INTEGRITY_CHECK", "-", "SUCCESS", "files=%d" % len(report))
        return report

    def system_status(self):
        return {
            "active_clients": self.sessions.list_active(),
            "max_clients": self.sessions.max_clients,
            "servers": self.storage.health_report(),
            "distribution": {n: self.storage.server_files(n) for n in self.storage.server_names},
        }
