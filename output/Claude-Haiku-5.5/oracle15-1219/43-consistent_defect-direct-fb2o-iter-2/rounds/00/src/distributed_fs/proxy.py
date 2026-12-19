"""Proxy layer: validates sessions, enforces permissions, manages replicas,
locks and operation queues. Clients talk only to this class."""

import os
import re
import shutil
import time

from distributed_fs import session as session_mgr
from distributed_fs.config import (
    CLIENTS_DIR,
    FILE_INDEX_FILE,
    SERVERS_DIR,
    TEMP_DIR,
    USERS_FILE,
    ensure_layout,
    load_system_config,
    read_json,
    write_json,
)
from distributed_fs.errors import FSError
from distributed_fs.filelock import file_lock
from distributed_fs.logger import log_event
from distributed_fs.permission import check_permission, normalize_permission
from distributed_fs.storage import (
    checksum,
    read_replica,
    remove_replica,
    replica_state,
    server_available,
    write_replica,
)

BUSY_WRITE_MSG = "File is being written by another process. Please retry later."
NAME_PATTERN = re.compile(r"[A-Za-z0-9._-]+")
QUEUE_LIMIT = 100


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _queue_path(file_id):
    return os.path.join(TEMP_DIR, f"queue_{file_id}.queue")


class Proxy:
    def __init__(self):
        ensure_layout()
        self.system_config = load_system_config()
        self.servers = list(self.system_config["storage_servers"])
        self.max_clients = int(self.system_config["max_clients"])
        self.timeout = float(self.system_config["operation_timeout"])
        self.max_file_size = int(self.system_config["max_file_size"])

    # ----------------------------------------------------------- helpers
    def _session(self, session_id):
        if not session_id:
            raise FSError("Please login first.")
        return session_mgr.get_session(session_id)

    @staticmethod
    def _check_name(name):
        if (
            not name
            or not NAME_PATTERN.fullmatch(name)
            or name.startswith(".")
            or name.endswith(".tmp")
        ):
            raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-'.")
        return name

    def _index_lock(self):
        return file_lock(
            "index",
            wait=10.0,
            busy_message="File index is busy. Please retry later.",
            stale_after=self.timeout,
        )

    @staticmethod
    def _load_index():
        return read_json(FILE_INDEX_FILE, {})

    @staticmethod
    def _save_index(index):
        write_json(FILE_INDEX_FILE, index)

    @staticmethod
    def _resolve(index, user, name):
        """Own file first, otherwise a unique file of this name from any user."""
        own = f"{user}_{name}"
        if own in index:
            return own
        matches = sorted(fid for fid, m in index.items() if m.get("name") == name)
        if not matches:
            raise FSError(f"File not found: {name}")
        if len(matches) > 1:
            raise FSError(
                f"Multiple files named '{name}' exist; use an owner-specific name."
            )
        return matches[0]

    def _locate(self, user, name, action):
        """Resolve the file, then verify the permission for action."""
        with self._index_lock():
            index = self._load_index()
            fid = self._resolve(index, user, name)
            check_permission(user, fid, index[fid], action)
            return fid

    @staticmethod
    def _replicate(servers, owner, file_id, data):
        return [s for s in servers if write_replica(s, owner, file_id, data)]

    @staticmethod
    def _enqueue(file_id, client_id, operation):
        path = _queue_path(file_id)
        queue = read_json(path, [])
        ts = time.time()
        queue.append(
            {
                "client_id": client_id,
                "timestamp": ts,
                "request_time": _now(),
                "operation": operation,
                "status": "pending",
            }
        )
        write_json(path, queue[-QUEUE_LIMIT:])
        return ts

    @staticmethod
    def _update_queue(file_id, ts, status):
        path = _queue_path(file_id)
        queue = read_json(path, [])
        for entry in queue:
            if entry.get("timestamp") == ts:
                entry["status"] = status
        write_json(path, queue)

    @staticmethod
    def _key_for_name(index, user, name):
        own = f"{user}_{name}"
        if own in index:
            return own
        matches = sorted(fid for fid, m in index.items() if m.get("name") == name)
        return matches[0] if matches else name

    # ------------------------------------------------------ session api
    def login(self, username, password, client_id):
        users = read_json(USERS_FILE, {})
        if not username or not isinstance(users, dict) or users.get(username) != password:
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "invalid credentials")
            raise FSError("Invalid username or password.")
        try:
            session_id = session_mgr.create_session(username, client_id, self.max_clients)
        except FSError:
            log_event(username, "LOGIN_FAILED", "-", "FAILURE", "max clients reached")
            raise
        log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS", f"client={client_id}")
        return session_id

    def logout(self, session_id):
        sess = self._session(session_id)
        session_mgr.remove_session(session_id)
        shutil.rmtree(os.path.join(CLIENTS_DIR, sess["client_id"]), ignore_errors=True)
        if os.path.isdir(TEMP_DIR):
            for entry in os.listdir(TEMP_DIR):
                if entry.startswith(sess["client_id"] + "_") and entry.endswith(".tmp"):
                    try:
                        os.remove(os.path.join(TEMP_DIR, entry))
                    except OSError:
                        pass
        log_event(sess["username"], "LOGOUT", "-", "SUCCESS", f"client={sess['client_id']}")
        return "Logged out."

    # -------------------------------------------------------- file api
    def create_file(self, session_id, file_name, permission):
        sess = self._session(session_id)
        user = sess["username"]
        name = self._check_name(file_name)
        level = normalize_permission(permission)
        fid = f"{user}_{name}"
        with self._index_lock():
            index = self._load_index()
            if fid in index:
                raise FSError("File already exists.")
            written = self._replicate(self.servers, user, fid, b"")
            if not written:
                raise FSError("No storage server is available.")
            index[fid] = {
                "owner": user,
                "name": name,
                "permission": level,
                "created": _now(),
                "updated": _now(),
                "size": 0,
                "checksum": checksum(b""),
                "replicas": list(self.servers),
            }
            self._save_index(index)
        log_event(
            user,
            "CREATE_FILE",
            fid,
            "SUCCESS",
            f"permission={level} replicas={','.join(written)}",
        )
        return "File created successfully."

    def read_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]
        name = self._check_name(file_name)
        fid = self._locate(user, name, "read")
        meta = self._load_index().get(fid)
        if meta is None:
            raise FSError("File not found.")
        owner = meta["owner"]
        copies = {s: read_replica(s, owner, fid) for s in meta["replicas"]}
        good = [
            s
            for s, raw in copies.items()
            if raw is not None and checksum(raw) == meta["checksum"]
        ]
        if not good:
            log_event(user, "READ_FILE", fid, "FAILURE", "no valid replica")
            raise FSError("File data is unavailable on all storage servers.")
        data = copies[good[0]]
        repaired = []
        for s in meta["replicas"]:
            if s not in good and server_available(s):
                if write_replica(s, owner, fid, data):
                    repaired.append(s)
        if repaired:
            log_event(
                user, "RECOVER_REPLICA", fid, "SUCCESS", f"servers={','.join(repaired)}"
            )
        log_event(user, "READ_FILE", fid, "SUCCESS", f"size={len(data)}")
        return data.decode("utf-8", errors="replace")

    def write_file(self, session_id, file_name, content):
        sess = self._session(session_id)
        user = sess["username"]
        name = self._check_name(file_name)
        data = str(content).encode("utf-8")
        if len(data) > self.max_file_size:
            raise FSError("File exceeds the 500KB size limit.")
        fid = self._locate(user, name, "write")
        with file_lock(fid, wait=0.0, busy_message=BUSY_WRITE_MSG, stale_after=self.timeout):
            ts = self._enqueue(fid, sess["client_id"], "WRITE")
            with self._index_lock():
                index = self._load_index()
                meta = index.get(fid)
                if meta is None:
                    raise FSError("File not found.")
                written = self._replicate(meta["replicas"], meta["owner"], fid, data)
                if not written:
                    self._update_queue(fid, ts, "failed")
                    raise FSError("No storage server is available.")
                meta["size"] = len(data)
                meta["checksum"] = checksum(data)
                meta["updated"] = _now()
                self._save_index(index)
            self._update_queue(fid, ts, "done")
        log_event(
            user,
            "WRITE_FILE",
            fid,
            "SUCCESS",
            f"size={len(data)} replicas={','.join(written)}",
        )
        return "File written successfully."

    def delete_file(self, session_id, file_name):
        sess = self._session(session_id)
        user = sess["username"]
        name = self._check_name(file_name)
        fid = self._locate(user, name, "delete")
        with file_lock(fid, wait=0.0, busy_message=BUSY_WRITE_MSG, stale_after=self.timeout):
            ts = self._enqueue(fid, sess["client_id"], "DELETE")
            with self._index_lock():
                index = self._load_index()
                meta = index.get(fid)
                if meta is None:
                    raise FSError("File not found.")
                for server in meta["replicas"]:
                    remove_replica(server, meta["owner"], fid)
                del index[fid]
                self._save_index(index)
            self._update_queue(fid, ts, "done")
        log_event(user, "DELETE_FILE", fid, "SUCCESS")
        return "File deleted successfully."

    def search_files(self, session_id, keyword):
        sess = self._session(session_id)
        user = sess["username"]
        kw = str(keyword).lower()
        index = self._load_index()
        cache_dir = os.path.join(CLIENTS_DIR, sess["client_id"], "cache")
        found = {}
        if os.path.isdir(cache_dir):
            for entry in sorted(os.listdir(cache_dir)):
                path = os.path.join(cache_dir, entry)
                if entry.endswith(".tmp") or not os.path.isfile(path):
                    continue
                if kw in entry.lower():
                    key = self._key_for_name(index, user, entry)
                    found.setdefault(key, []).append("cache")
        for server in self.servers:
            base = os.path.join(SERVERS_DIR, server)
            if not server_available(server):
                continue
            for owner in sorted(os.listdir(base)):
                odir = os.path.join(base, owner)
                if not os.path.isdir(odir):
                    continue
                for fid in sorted(os.listdir(odir)):
                    path = os.path.join(odir, fid)
                    if fid.endswith(".tmp") or not os.path.isfile(path):
                        continue
                    display = index[fid]["name"] if fid in index else fid
                    if kw in display.lower():
                        found.setdefault(fid, []).append(server)
        results = [
            {"file": key, "locations": locs} for key, locs in sorted(found.items())
        ]
        log_event(user, "SEARCH_FILES", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        sess = self._session(session_id)
        user = sess["username"]
        target = owner or user
        index = self._load_index()
        cache_dir = os.path.join(CLIENTS_DIR, sess["client_id"], "cache")
        out = []
        for fid, meta in sorted(index.items()):
            if meta.get("owner") != target:
                continue
            replicas = {
                s: replica_state(s, meta["owner"], fid, meta["checksum"])
                for s in meta["replicas"]
            }
            out.append(
                {
                    "file": fid,
                    "name": meta["name"],
                    "owner": meta["owner"],
                    "permission": meta["permission"],
                    "size": meta.get("size", 0),
                    "replicas": replicas,
                    "cached": os.path.isfile(os.path.join(cache_dir, meta["name"])),
                }
            )
        log_event(user, "LIST_FILES", target, "SUCCESS", f"count={len(out)}")
        return out

    def integrity_check(self, session_id):
        sess = self._session(session_id)
        user = sess["username"]
        index = self._load_index()
        results = []
        for fid, meta in sorted(index.items()):
            owner = meta["owner"]
            states = {
                s: replica_state(s, owner, fid, meta["checksum"]) for s in meta["replicas"]
            }
            good = [s for s, st in states.items() if st == "OK"]
            if not good:
                status = "UNRECOVERABLE"
            else:
                data = read_replica(good[0], owner, fid)
                for s, st in states.items():
                    if st != "OK" and data is not None and server_available(s):
                        if write_replica(s, owner, fid, data):
                            states[s] = "RECOVERED"
                if all(st in ("OK", "RECOVERED") for st in states.values()):
                    status = (
                        "RECOVERED"
                        if any(st == "RECOVERED" for st in states.values())
                        else "CONSISTENT"
                    )
                else:
                    status = "DEGRADED"
            results.append({"file": fid, "replicas": states, "status": status})
        log_event(user, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(results)}")
        return results

    # ----------------------------------------------------- system api
    def status(self):
        sessions = session_mgr.active_sessions()
        servers = {
            s: {"available": server_available(s), "path": os.path.join(SERVERS_DIR, s)}
            for s in self.servers
        }
        index = self._load_index()
        distribution = {}
        for fid, meta in sorted(index.items()):
            distribution[fid] = [
                s
                for s in meta["replicas"]
                if replica_state(s, meta["owner"], fid, meta["checksum"]) == "OK"
            ]
        return {
            "active_sessions": len(sessions),
            "max_clients": self.max_clients,
            "servers": servers,
            "distribution": distribution,
        }

    def config_info(self):
        return {
            "storage_servers": len(self.servers),
            "max_clients": self.max_clients,
            "cache_size": int(self.system_config["cache_size"]),
            "operation_timeout": self.timeout,
        }

    def init_system(self):
        ensure_layout()
        return "System initialized."

    def cleanup_system(self):
        for base in (SERVERS_DIR, CLIENTS_DIR, LOGS_DIR):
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
        ensure_layout()
        with self._index_lock():
            self._save_index({})
        return "System cleaned up. Configuration preserved."
