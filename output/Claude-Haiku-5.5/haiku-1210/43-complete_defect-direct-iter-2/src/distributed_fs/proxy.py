"""Proxy server: coordinates sessions, permissions, storage, metadata and logging."""
import os
import shutil
import time

from distributed_fs import paths
from distributed_fs.config import (
    ensure_default_configs,
    get_permission,
    load_system_config,
    load_users,
    remove_permission,
    set_permission,
)
from distributed_fs.errors import (
    AuthError,
    BusyError,
    FSError,
    NotFoundError,
    PermissionDenied,
    SessionError,
    StorageError,
)
from distributed_fs.fileutil import sha256_text, validate_name
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.metadata import MetadataStore
from distributed_fs.opqueue import OperationQueue
from distributed_fs.permissions import PERMISSION_LEVELS, check_permission
from distributed_fs.sessions import SessionManager
from distributed_fs.storage import StorageCluster, make_file_id


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Proxy:
    def __init__(self):
        paths.ensure_layout()
        ensure_default_configs()
        self.system_config = load_system_config()
        for server in self.system_config["storage_servers"]:
            os.makedirs(os.path.join(paths.SERVERS_DIR, server), exist_ok=True)
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_bytes = int(self.system_config["max_file_size"])
        self.storage = StorageCluster(self.system_config["storage_servers"])
        self.metadata = MetadataStore(timeout=self.timeout)
        self.sessions = SessionManager(self.system_config["max_clients"], self.timeout)

    # ------------------------------------------------------------------ helpers
    def _session(self, session_id):
        sess = self.sessions.get(session_id) if session_id else None
        if not sess or sess.get("status") != "online":
            raise SessionError("Please login first.")
        return sess

    def _run(self, sess, operation, target, params, fn):
        """Execute ``fn`` wrapped in a queue record stored in temp/."""
        queue = OperationQueue(sess["client_id"])
        path, record = queue.submit(operation, sess["username"], target, params)
        try:
            result = fn()
        except Exception as exc:
            code = getattr(exc, "code", 500)
            message = getattr(exc, "message", str(exc))
            queue.complete(path, record, code, message)
            if isinstance(exc, FSError):
                log_operation(sess["username"], operation, target, "FAILED", details=message)
            raise
        queue.complete(path, record, 200, "OK")
        return result

    def _find(self, user, name):
        files = self.metadata.all()
        own = make_file_id(user, name)
        if own in files:
            return own, files[own]
        for file_id in sorted(files):
            if files[file_id].get("name") == name:
                return file_id, files[file_id]
        return None, None

    def _heal(self, file_id, owner, checksum):
        """Inspect replicas, repair bad ones from a good copy. Returns (statuses, repaired, content)."""
        statuses, contents = self.storage.inspect(file_id, owner, checksum)
        good = [s for s, st in statuses.items() if st == "OK"]
        if not good:
            return statuses, [], None
        content = contents[good[0]]
        repaired = []
        if any(st != "OK" for st in statuses.values()):
            repaired = self.storage.recover(file_id, owner, content, statuses)
        return statuses, repaired, content

    # ------------------------------------------------------------ session ops
    def login(self, username, password, client_id=None):
        client_id = client_id or f"client_{os.getpid()}"
        users = load_users()
        if username not in users:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", details="unknown user")
            raise AuthError("User does not exist.")
        if users[username] != password:
            log_operation(username, "LOGIN_FAILED", "-", "FAILED", details="wrong password")
            raise AuthError("Invalid password.")
        session_id = self.sessions.create(username, client_id)
        log_operation(username, "LOGIN_SUCCESS", "-", "SUCCESS",
                      details=f"session={session_id} client={client_id}")
        return session_id

    def logout(self, session_id):
        sess = self.sessions.get(session_id) if session_id else None
        if sess and sess.get("status") == "online":
            self.sessions.end(session_id)
            log_operation(sess["username"], "LOGOUT", "-", "SUCCESS")

    # ------------------------------------------------------------ access control
    def verify_access(self, session_id, file_name, operation):
        """Check permission for ``operation`` on the file. Returns metadata copy or raises."""
        sess = self._session(session_id)
        user = sess["username"]
        validate_name(file_name)
        file_id, meta = self._find(user, file_name)
        if file_id is None:
            raise NotFoundError("File not found.")
        level = get_permission(file_id)
        allowed = check_permission(user, meta["owner"], level, operation)
        log_operation(user, "PERMISSION_CHECK", file_id, "GRANTED" if allowed else "DENIED",
                      permission=level, details=f"operation={operation}")
        if not allowed:
            raise PermissionDenied("Permission denied.")
        return dict(meta, file_id=file_id, permission=level)

    # ------------------------------------------------------------ file ops
    def create_file(self, session_id, file_name, permission):
        sess = self._session(session_id)
        user = sess["username"]

        def op():
            validate_name(file_name)
            if permission not in PERMISSION_LEVELS:
                raise FSError("Invalid permission. Choose from: full, writable, readonly, private.")
            file_id = make_file_id(user, file_name)
            with self.metadata.lock():
                if self.metadata.get(file_id) is not None:
                    raise FSError("File already exists.")
                written = self.storage.write_replicas(file_id, user, "")
                now = _now()
                self.metadata.put(file_id, {
                    "name": file_name,
                    "owner": user,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": sha256_text(""),
                    "replicas": written,
                })
            set_permission(file_id, permission)
            log_operation(user, "PERMISSION_CHECK", file_id, "GRANTED", permission=permission,
                          details="operation=create")
            log_operation(user, "CREATE_FILE", file_id, "SUCCESS", permission=permission,
                          details=f"replicas={','.join(written)}")
            return file_id

        return self._run(sess, "CREATE_FILE", file_name, {"permission": permission}, op)

    def read_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]

        def op():
            meta = self.verify_access(session_id, file_name, "read")
            statuses, repaired, content = self._heal(meta["file_id"], meta["owner"], meta["checksum"])
            if content is None:
                raise StorageError("No consistent replica available.")
            if repaired:
                log_operation(user, "RECOVERY", meta["file_id"], "SUCCESS",
                              details=f"restored={','.join(repaired)}")
            log_operation(user, "READ_FILE", meta["file_id"], "SUCCESS", permission=meta["permission"])
            return content

        return self._run(sess, "READ_FILE", file_name, {}, op)

    def write_file(self, session_id, file_name, content):
        sess = self._session(session_id)
        user = sess["username"]

        def op():
            if not isinstance(content, str):
                raise FSError("Content must be text.")
            if len(content.encode("utf-8")) > self.max_file_bytes:
                raise FSError("File exceeds the 500KB size limit.")
            meta = self.verify_access(session_id, file_name, "write")
            file_id, owner = meta["file_id"], meta["owner"]
            lock = FileLock(f"file:{file_id}", timeout=self.timeout, wait=0)
            if not lock.acquire(wait=0):
                raise BusyError("File is being written by another process, please retry later.")
            try:
                written = self.storage.write_replicas(file_id, owner, content)
                with self.metadata.lock():
                    record = self.metadata.get(file_id)
                    if record is None:
                        raise NotFoundError("File not found.")
                    record.update({
                        "size": len(content.encode("utf-8")),
                        "checksum": sha256_text(content),
                        "modified": _now(),
                        "replicas": written,
                    })
                    self.metadata.put(file_id, record)
            finally:
                lock.release()
            log_operation(user, "WRITE_FILE", file_id, "SUCCESS", permission=meta["permission"],
                          details=f"replicas={','.join(written)}")
            return None

        return self._run(sess, "WRITE_FILE", file_name, {"size": len(content)}, op)

    def delete_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]

        def op():
            meta = self.verify_access(session_id, file_name, "delete")
            file_id, owner = meta["file_id"], meta["owner"]
            lock = FileLock(f"file:{file_id}", timeout=self.timeout, wait=0)
            if not lock.acquire(wait=0):
                raise BusyError("File is being written by another process, please retry later.")
            try:
                self.storage.delete_replicas(file_id, owner)
                with self.metadata.lock():
                    self.metadata.remove(file_id)
                remove_permission(file_id)
            finally:
                lock.release()
            log_operation(user, "DELETE_FILE", file_id, "SUCCESS", permission=meta["permission"])
            return None

        return self._run(sess, "DELETE_FILE", file_name, {}, op)

    def search_files(self, session_id, keyword):
        sess = self._session(session_id)
        user = sess["username"]

        def op():
            files = self.metadata.all()
            found = {}
            needle = keyword.lower()
            for server, _owner, file_id in self.storage.scan():
                record = files.get(file_id)
                if record and needle in record.get("name", "").lower():
                    entry = found.setdefault(file_id, {
                        "file_id": file_id,
                        "name": record["name"],
                        "owner": record["owner"],
                        "locations": [],
                    })
                    entry["locations"].append(server)
            results = sorted(found.values(), key=lambda e: (e["name"], e["owner"]))
            log_operation(user, "SEARCH_FILE", keyword, "SUCCESS", details=f"matches={len(results)}")
            return results

        return self._run(sess, "SEARCH_FILE", keyword, {}, op)

    def list_files(self, session_id, owner=None):
        sess = self._session(session_id)
        target = owner or sess["username"]

        def op():
            files = self.metadata.all()
            rows = []
            for file_id in sorted(files):
                record = files[file_id]
                if record.get("owner") != target:
                    continue
                statuses, _contents = self.storage.inspect(file_id, record["owner"], record["checksum"])
                rows.append({
                    "file_id": file_id,
                    "name": record["name"],
                    "owner": record["owner"],
                    "permission": get_permission(file_id),
                    "size": record.get("size", 0),
                    "modified": record.get("modified", "-"),
                    "replicas": statuses,
                })
            return rows

        return self._run(sess, "LIST_FILES", target, {}, op)

    # ------------------------------------------------------------ system ops
    def integrity_check(self):
        report = []
        files = self.metadata.all()
        for file_id in sorted(files):
            record = files[file_id]
            statuses, repaired, content = self._heal(file_id, record["owner"], record["checksum"])
            view = {s: ("RECOVERED" if s in repaired else st) for s, st in statuses.items()}
            if content is None:
                state = "LOST"
            elif all(v == "OK" for v in view.values()):
                state = "CONSISTENT"
            elif all(v in ("OK", "RECOVERED") for v in view.values()):
                state = "REPAIRED"
            else:
                state = "DEGRADED"
            report.append({
                "file_id": file_id,
                "name": record["name"],
                "owner": record["owner"],
                "replicas": view,
                "status": state,
            })
            log_operation("system", "INTEGRITY_CHECK", file_id, state,
                          details=",".join(f"{s}={v}" for s, v in view.items()))
        return report

    def status(self):
        return {
            "clients": self.sessions.active(),
            "servers": self.storage.health(),
            "distribution": self.storage.distribution(),
            "file_count": len(self.metadata.all()),
        }

    def config_info(self):
        return {
            "storage_servers": len(self.storage.server_names),
            "max_clients": self.sessions.max_clients,
            "cache_size": self.system_config["cache_size"],
            "operation_timeout": self.timeout,
            "max_file_size": self.max_file_bytes,
        }

    def cleanup(self):
        for base in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            if not os.path.isdir(base):
                continue
            for entry in os.listdir(base):
                target = os.path.join(base, entry)
                if os.path.isdir(target) and not os.path.islink(target):
                    shutil.rmtree(target, ignore_errors=True)
                else:
                    try:
                        os.remove(target)
                    except OSError:
                        pass
        paths.ensure_layout()
        for server in self.storage.server_names:
            os.makedirs(os.path.join(paths.SERVERS_DIR, server), exist_ok=True)
