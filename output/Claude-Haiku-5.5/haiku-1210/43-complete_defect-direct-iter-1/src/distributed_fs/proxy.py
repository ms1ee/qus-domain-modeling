"""Proxy server: authentication, permissions, replication, recovery and cache coordination."""

import os
import shutil
import time
import uuid
from contextlib import contextmanager

from distributed_fs import auth, config, opqueue, oplog, paths, permissions, session_store
from distributed_fs.json_store import JsonStore
from distributed_fs.locks import FileLock
from distributed_fs.storage import StorageServer, sha256_bytes

BUSY_MESSAGE = "File is being written by another process, please retry later."
_METADATA = JsonStore(paths.METADATA_FILE, "metadata", dict)
_INVALID_NAME_CHARS = set('/\\:*?"<>|')


class ProxyError(Exception):
    """Error reported to the user."""


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _validate_name(name):
    if (not name or name in (".", "..") or name.startswith(".")
            or any(ch in _INVALID_NAME_CHARS for ch in name)):
        raise ProxyError("Invalid file name.")


def _remove_contents(directory):
    if not os.path.isdir(directory):
        return
    for entry in os.listdir(directory):
        path = os.path.join(directory, entry)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass


class Proxy:
    def __init__(self):
        paths.ensure_base_dirs()
        config.ensure_default_configs()
        self.system_config = config.load_system_config()
        self.servers = [StorageServer(name) for name in paths.SERVER_NAMES]
        self.max_clients = int(self.system_config["max_clients"])
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ------------------------------------------------------------------ helpers

    def _session(self, session_id):
        if not session_id:
            raise ProxyError("Please login first.")
        record = session_store.get(session_id)
        if record is None or record.get("status") != "online":
            raise ProxyError("Session is invalid. Please login again.")
        return record

    @contextmanager
    def _queued(self, session, operation, target):
        path = opqueue.enqueue(session["session_id"], session["client_id"], operation, target)
        status = "done"
        try:
            yield
        except Exception:
            status = "failed"
            raise
        finally:
            opqueue.complete(path, status)

    @contextmanager
    def _file_lock(self, identifier, wait):
        lock = FileLock(f"write:{identifier}", stale_after=self.timeout, wait=wait)
        if not lock.acquire():
            raise ProxyError(BUSY_MESSAGE)
        try:
            yield
        finally:
            lock.release()

    def _check(self, user, owner, identifier, operation):
        level = permissions.get_permission(identifier)
        granted = permissions.check(user, owner, level, operation)
        oplog.log_permission(user, operation, identifier, level, granted)
        if not granted:
            raise ProxyError("Permission denied.")
        return level

    def _resolve(self, user, file_name):
        metadata = _METADATA.read()
        own = f"{user}_{file_name}"
        if own in metadata:
            return own
        for identifier in sorted(metadata):
            if metadata[identifier].get("file_name") == file_name:
                return identifier
        return None

    def _inspect(self, server, meta):
        """Return (state, data) for a replica: OK, MISSING, CORRUPTED or DOWN."""
        if not server.is_healthy():
            return "DOWN", None
        data = server.read(meta["owner"], meta["file_name"])
        if data is None:
            return "MISSING", None
        if sha256_bytes(data) != meta.get("checksum"):
            return "CORRUPTED", None
        return "OK", data

    def _distribution(self, meta):
        return {server.name: self._inspect(server, meta)[0] for server in self.servers}

    def _quick_read(self, meta):
        """Return content only if every server holds a verified replica."""
        data = None
        all_ok = True
        for server in self.servers:
            state, content = self._inspect(server, meta)
            if state != "OK":
                all_ok = False
            elif data is None:
                data = content
        return data if all_ok else None

    def _sync_replicas(self, identifier):
        """Recover missing/corrupted replicas from a verified copy. Caller holds the file lock."""
        meta = _METADATA.read().get(identifier)
        if meta is None:
            return None, {"repaired": [], "replicas": [], "lost": True}
        good = None
        for server in self.servers:
            state, data = self._inspect(server, meta)
            if state == "OK":
                good = data
                break
        if good is None:
            return None, {"repaired": [], "replicas": [], "lost": True}

        repaired, replicas = [], []
        for server in self.servers:
            state, _ = self._inspect(server, meta)
            if state == "DOWN":
                continue
            if state != "OK":
                try:
                    server.write(meta["owner"], meta["file_name"], good)
                except OSError:
                    continue
                repaired.append(server.name)
            replicas.append(server.name)

        if replicas != meta.get("replicas"):
            def mutate(data):
                if identifier in data:
                    data[identifier]["replicas"] = replicas
            _METADATA.update(mutate)
        return good, {"repaired": repaired, "replicas": replicas, "lost": False}

    def _sync_locked(self, identifier):
        with self._file_lock(identifier, wait=self.timeout):
            return self._sync_replicas(identifier)

    def _store_replicas(self, owner, file_name, data):
        written = []
        for server in self.servers:
            if not server.is_healthy():
                continue
            try:
                server.write(owner, file_name, data)
            except OSError:
                continue
            written.append(server.name)
        if not written:
            raise ProxyError("No storage server is available.")
        return written

    def _invalidate_caches(self, file_name, exclude=None):
        for record in session_store.online_sessions():
            if record.get("session_id") == exclude:
                continue
            cache_dir = record.get("cache_dir")
            if not cache_dir:
                continue
            path = os.path.join(cache_dir, file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    # ------------------------------------------------------------ session ops

    def login(self, username, password):
        try:
            auth.authenticate(username, password)
        except auth.AuthError as exc:
            oplog.log(username, "LOGIN_FAILED", None, "FAILURE", str(exc))
            raise ProxyError(str(exc))

        pid = os.getpid()
        record = {
            "session_id": uuid.uuid4().hex,
            "client_id": f"client_{pid}",
            "username": username,
            "status": "online",
            "pid": pid,
            "login_time": _now(),
            "cache_dir": paths.client_cache_dir(pid),
        }
        try:
            session_store.register(record, self.max_clients)
        except session_store.ClientLimitError as exc:
            oplog.log(username, "LOGIN_REJECTED", None, "FAILURE", str(exc))
            raise ProxyError(str(exc))
        oplog.log(username, "LOGIN_SUCCESS", None, "SUCCESS", f"client={record['client_id']}")
        return record["session_id"]

    def logout(self, session_id):
        session = self._session(session_id)
        session_store.unregister(session_id)
        oplog.log(session["username"], "LOGOUT", None, "SUCCESS", f"client={session['client_id']}")

    # -------------------------------------------------------------- file ops

    def create_file(self, session_id, file_name, permission):
        session = self._session(session_id)
        user = session["username"]
        _validate_name(file_name)
        if not permissions.is_valid_level(permission):
            raise ProxyError("Invalid permission. Use full, writable, readonly or private.")
        identifier = f"{user}_{file_name}"

        with self._queued(session, "CREATE_FILE", identifier):
            with self._file_lock(identifier, wait=0):
                if identifier in _METADATA.read():
                    raise ProxyError("File already exists.")
                data = b""
                written = self._store_replicas(user, file_name, data)
                now = _now()
                meta = {
                    "owner": user,
                    "file_name": file_name,
                    "identifier": identifier,
                    "created": now,
                    "modified": now,
                    "size": 0,
                    "checksum": sha256_bytes(data),
                    "replicas": written,
                }

                def mutate(store):
                    store[identifier] = meta
                _METADATA.update(mutate)
                permissions.set_permission(identifier, permission)

        oplog.log(user, "CREATE_FILE", identifier, "SUCCESS", f"permission={permission}")
        return None

    def read_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        identifier = self._resolve(user, file_name)
        if identifier is None:
            raise ProxyError("File not found.")
        meta = _METADATA.read().get(identifier)
        if meta is None:
            raise ProxyError("File not found.")
        self._check(user, meta["owner"], identifier, "read")

        with self._queued(session, "READ_FILE", identifier):
            data = self._quick_read(meta)
            if data is None:
                data, info = self._sync_locked(identifier)
                if info["repaired"]:
                    oplog.log(user, "RECOVER_REPLICA", identifier, "SUCCESS",
                              f"repaired={','.join(info['repaired'])}")
                if data is None:
                    raise ProxyError("File data is unavailable: no valid replica exists.")

        oplog.log(user, "READ_FILE", identifier, "SUCCESS", f"size={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        session = self._session(session_id)
        user = session["username"]
        if not isinstance(content, str):
            raise ProxyError("Content must be text.")
        data = content.encode("utf-8")
        if len(data) > self.max_file_size:
            raise ProxyError("File exceeds the 500KB size limit.")
        identifier = self._resolve(user, file_name)
        if identifier is None:
            raise ProxyError("File not found.")
        meta = _METADATA.read().get(identifier)
        if meta is None:
            raise ProxyError("File not found.")
        self._check(user, meta["owner"], identifier, "write")

        with self._queued(session, "WRITE_FILE", identifier):
            with self._file_lock(identifier, wait=0):
                written = self._store_replicas(meta["owner"], meta["file_name"], data)
                checksum = sha256_bytes(data)

                def mutate(store):
                    if identifier in store:
                        store[identifier].update(size=len(data), checksum=checksum,
                                                 modified=_now(), replicas=written)
                _METADATA.update(mutate)

        self._invalidate_caches(file_name, exclude=session["session_id"])
        oplog.log(user, "WRITE_FILE", identifier, "SUCCESS",
                  f"size={len(data)} replicas={','.join(written)}")
        return None

    def delete_file(self, session_id, file_name):
        session = self._session(session_id)
        user = session["username"]
        identifier = self._resolve(user, file_name)
        if identifier is None:
            raise ProxyError("File not found.")
        meta = _METADATA.read().get(identifier)
        if meta is None:
            raise ProxyError("File not found.")
        self._check(user, meta["owner"], identifier, "delete")

        with self._queued(session, "DELETE_FILE", identifier):
            with self._file_lock(identifier, wait=0):
                for server in self.servers:
                    if server.is_healthy():
                        server.delete(meta["owner"], meta["file_name"])

                def mutate(store):
                    store.pop(identifier, None)
                _METADATA.update(mutate)
                permissions.remove_permission(identifier)

        self._invalidate_caches(meta["file_name"], exclude=None)
        oplog.log(user, "DELETE_FILE", identifier, "SUCCESS", "")
        return None

    def search_files(self, session_id, keyword):
        session = self._session(session_id)
        user = session["username"]
        if not keyword:
            raise ProxyError("Usage: search <keyword>")
        needle = keyword.lower()

        cache_names = set()
        cache_dir = session.get("cache_dir")
        if cache_dir and os.path.isdir(cache_dir):
            cache_names = set(os.listdir(cache_dir))

        results = []
        metadata = _METADATA.read()
        for identifier in sorted(metadata):
            meta = metadata[identifier]
            name = meta["file_name"]
            if needle not in name.lower():
                continue
            level = permissions.get_permission(identifier)
            if not permissions.check(user, meta["owner"], level, "read"):
                continue
            distribution = self._distribution(meta)
            locations = []
            if name in cache_names:
                locations.append("cache")
            locations.extend(srv for srv, state in distribution.items() if state == "OK")
            results.append({
                "file": name,
                "owner": meta["owner"],
                "identifier": identifier,
                "permission": level,
                "locations": locations,
            })
        oplog.log(user, "SEARCH_FILE", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        session = self._session(session_id)
        user = session["username"]
        target = owner or user
        metadata = _METADATA.read()
        rows = []
        for identifier in sorted(metadata):
            meta = metadata[identifier]
            if meta["owner"] != target:
                continue
            level = permissions.get_permission(identifier)
            if not permissions.check(user, target, level, "read"):
                continue
            rows.append({
                "file": meta["file_name"],
                "owner": target,
                "identifier": identifier,
                "permission": level,
                "size": meta.get("size", 0),
                "distribution": self._distribution(meta),
            })
        oplog.log(user, "LIST_FILES", target, "SUCCESS", f"count={len(rows)}")
        return rows

    # ----------------------------------------------------- integrity / status

    def integrity_check(self):
        report = []
        metadata = _METADATA.read()
        for identifier in sorted(metadata):
            before = self._distribution(metadata[identifier])
            try:
                _, info = self._sync_locked(identifier)
            except ProxyError as exc:
                report.append({"identifier": identifier, "file": metadata[identifier]["file_name"],
                               "owner": metadata[identifier]["owner"], "before": before,
                               "after": before, "recovered": [], "consistent": False,
                               "error": str(exc)})
                continue
            current = _METADATA.read().get(identifier)
            after = self._distribution(current) if current else {}
            consistent = bool(after) and "OK" in after.values() and all(
                state in ("OK", "DOWN") for state in after.values())
            report.append({
                "identifier": identifier,
                "file": metadata[identifier]["file_name"],
                "owner": metadata[identifier]["owner"],
                "before": before,
                "after": after,
                "recovered": info["repaired"],
                "consistent": consistent,
                "error": None,
            })
        oplog.log("system", "INTEGRITY_CHECK", "all", "SUCCESS", f"files={len(report)}")
        return report

    def status(self):
        clients = []
        for record in session_store.online_sessions():
            clients.append({key: record.get(key) for key in
                            ("session_id", "client_id", "username", "status", "login_time")})
        servers = []
        for server in self.servers:
            healthy = server.is_healthy()
            servers.append({
                "name": server.name,
                "status": "ONLINE" if healthy else "OFFLINE",
                "files": server.file_count() if healthy else 0,
            })
        metadata = _METADATA.read()
        files = []
        for identifier in sorted(metadata):
            meta = metadata[identifier]
            files.append({
                "file": meta["file_name"],
                "owner": meta["owner"],
                "replicas": list(meta.get("replicas", [])),
            })
        return {
            "clients": clients,
            "max_clients": self.max_clients,
            "servers": servers,
            "files": files,
        }

    def get_config(self):
        return dict(self.system_config)

    def init_system(self):
        paths.ensure_base_dirs()
        config.ensure_default_configs()
        oplog.log("system", "INIT_SYSTEM", None, "SUCCESS", "")

    def cleanup_system(self):
        for directory in (paths.SERVERS_DIR, paths.CLIENTS_DIR, paths.LOGS_DIR):
            _remove_contents(directory)
        paths.ensure_base_dirs()
