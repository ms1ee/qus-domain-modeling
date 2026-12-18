import copy
import json
import os
import re
import shutil
import time

from distributed_fs import config, logger
from distributed_fs.errors import FSError
from distributed_fs.fsutil import locked, read_json, write_json
from distributed_fs.permission import check_permission, normalize_level
from distributed_fs.session import SessionManager
from distributed_fs.storage import StorageManager, sha256_hex

NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
INDEX_LOCK_PATH = os.path.join(config.TEMP_DIR, "index.lock")
WRITE_BUSY_MESSAGE = "File is being written by another process, please retry later."
INDEX_BUSY_MESSAGE = "File index is busy, please retry later."


def validate_name(name):
    if not name or name in (".", "..") or not NAME_PATTERN.match(name):
        raise FSError("Invalid file name. Use letters, digits, '.', '_' or '-' (max 100 characters).")
    return name


def make_file_id(owner, file_name):
    return f"{owner}_{file_name}"


class Proxy:
    """Proxy server: authenticates users, enforces permissions, coordinates storage."""

    def __init__(self):
        config.ensure_layout()
        self.system_config = self._load_system_config()
        self.storage = StorageManager(self.system_config["storage_servers"])
        self.sessions = SessionManager(int(self.system_config["max_clients"]))
        self.operation_timeout = float(self.system_config["operation_timeout"])

    @staticmethod
    def _load_system_config():
        cfg = copy.deepcopy(config.DEFAULT_SYSTEM_CONFIG)
        cfg.update(read_json(config.SYSTEM_CONFIG_FILE, {}))
        return cfg

    # ----- helpers -------------------------------------------------------

    def _username(self, session_id):
        return self.sessions.get(session_id)["username"]

    def _index(self):
        return read_json(config.FILE_INDEX_FILE, {})

    def _update_index(self, mutate):
        with locked(INDEX_LOCK_PATH, stale_after=60, wait_for=10, busy_message=INDEX_BUSY_MESSAGE):
            index = read_json(config.FILE_INDEX_FILE, {})
            result = mutate(index)
            write_json(config.FILE_INDEX_FILE, index)
        return result

    def _file_lock(self, file_id):
        return locked(
            os.path.join(config.TEMP_DIR, f"{file_id}.lock"),
            stale_after=self.operation_timeout,
            wait_for=0,
            busy_message=WRITE_BUSY_MESSAGE,
        )

    def _queue_operation(self, file_id, username, operation):
        os.makedirs(config.TEMP_DIR, exist_ok=True)
        path = os.path.join(config.TEMP_DIR, f"queue_{file_id}.queue")
        entry = {
            "client_id": f"client_{os.getpid()}",
            "user": username,
            "timestamp": time.time(),
            "operation": operation,
            "file": file_id,
        }
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

    def _invalidate_caches(self, file_name):
        if not os.path.isdir(config.CLIENTS_DIR):
            return
        for client_dir in os.listdir(config.CLIENTS_DIR):
            path = os.path.join(config.CLIENTS_DIR, client_dir, "cache", file_name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _resolve(self, username, name):
        index = self._index()
        own = index.get(make_file_id(username, name))
        if own and own.get("owner") == username and self.storage.exists_anywhere(username, own["file_id"]):
            return own
        candidates = sorted(
            (
                meta for meta in index.values()
                if meta.get("file_name") == name
                and meta.get("owner") != username
                and self.storage.exists_anywhere(meta["owner"], meta["file_id"])
            ),
            key=lambda m: m["owner"],
        )
        if candidates:
            return candidates[0]
        raise FSError("File not found.")

    def _check(self, username, meta, action):
        if not check_permission(username, meta["owner"], meta["permission"], action, meta["file_id"]):
            raise FSError("Permission denied.")

    def _read_content(self, meta):
        owner, fid = meta["owner"], meta["file_id"]
        data, statuses = self.storage.fetch_valid(owner, fid, meta.get("sha256"))
        if data is None:
            raise FSError("File data is unavailable on all storage servers.")
        if any(status != "ok" for status in statuses.values()):
            repaired = self.storage.repair(owner, fid, data, statuses)
            if repaired:
                logger.log_event("system", "RECOVER_REPLICA", fid, "SUCCESS", f"servers={','.join(repaired)}")
        return data

    # ----- session -------------------------------------------------------

    def login(self, username, password):
        try:
            session_id = self.sessions.login(username, password)
        except FSError as exc:
            logger.log_event(username, "LOGIN_FAILED", "-", "FAILED", str(exc))
            raise
        logger.log_event(username, "LOGIN_SUCCESS", "-", "SUCCESS")
        return session_id

    def logout(self, session_id):
        username = self._username(session_id)
        self.sessions.remove(session_id)
        logger.log_event(username, "LOGOUT", "-", "SUCCESS")
        return username

    # ----- file operations -----------------------------------------------

    def create_file(self, session_id, file_name, permission):
        username = self._username(session_id)
        name = validate_name(file_name)
        level = normalize_level(permission)
        file_id = make_file_id(username, name)

        def mutate(index):
            existing = index.get(file_id)
            if existing and self.storage.exists_anywhere(username, file_id):
                raise FSError("File already exists.")
            written = self.storage.write_replicas(username, file_id, b"")
            if not written:
                raise FSError("No healthy storage server available.")
            meta = {
                "file_id": file_id,
                "file_name": name,
                "owner": username,
                "permission": level,
                "created": time.time(),
                "size": 0,
                "sha256": sha256_hex(b""),
                "replicas": list(self.storage.server_ids),
            }
            index[file_id] = meta
            return meta

        self._update_index(mutate)
        logger.log_event(username, "CREATE_FILE", file_id, "SUCCESS", f"permission={level}")

    def read_file(self, session_id, file_name):
        username = self._username(session_id)
        meta = self._resolve(username, validate_name(file_name))
        self._check(username, meta, "read")
        data = self._read_content(meta)
        logger.log_event(username, "READ_FILE", meta["file_id"], "SUCCESS", f"size={len(data)}")
        return data.decode("utf-8", errors="replace")

    def check_access(self, session_id, file_name, action):
        """Verify that the session may perform `action` on the file; raises FSError otherwise."""
        username = self._username(session_id)
        meta = self._resolve(username, validate_name(file_name))
        self._check(username, meta, action)

    def write_file(self, session_id, file_name, content):
        username = self._username(session_id)
        name = validate_name(file_name)
        meta = self._resolve(username, name)
        self._check(username, meta, "write")
        data = content.encode("utf-8")
        if len(data) > config.MAX_FILE_BYTES:
            raise FSError("File exceeds the 500KB size limit.")
        file_id = meta["file_id"]
        with self._file_lock(file_id):
            self._queue_operation(file_id, username, "WRITE")
            written = self.storage.write_replicas(meta["owner"], file_id, data)
            if not written:
                raise FSError("No healthy storage server available.")
            digest = sha256_hex(data)

            def mutate(index):
                entry = index.get(file_id)
                if entry:
                    entry["size"] = len(data)
                    entry["sha256"] = digest
                    entry["modified"] = time.time()

            self._update_index(mutate)
            self._invalidate_caches(meta["file_name"])
        logger.log_event(username, "WRITE_FILE", file_id, "SUCCESS", f"size={len(data)}")

    def delete_file(self, session_id, file_name):
        username = self._username(session_id)
        meta = self._resolve(username, validate_name(file_name))
        self._check(username, meta, "delete")
        file_id = meta["file_id"]
        with self._file_lock(file_id):
            self._queue_operation(file_id, username, "DELETE")
            self.storage.delete_replicas(meta["owner"], file_id)
            self._update_index(lambda index: index.pop(file_id, None))
            self._invalidate_caches(meta["file_name"])
        logger.log_event(username, "DELETE_FILE", file_id, "SUCCESS")

    def search(self, session_id, keyword):
        username = self._username(session_id)
        kw = keyword.lower()
        index = self._index()
        found = {}
        for sid in self.storage.server_ids:
            for owner, fname in self.storage.list_stored(sid):
                meta = index.get(fname)
                if not meta or meta.get("owner") != owner:
                    continue
                if kw not in meta["file_name"].lower():
                    continue
                entry = found.setdefault(fname, [meta, []])
                entry[1].append(sid)
        results = []
        for fid in sorted(found):
            meta, servers = found[fid]
            if check_permission(username, meta["owner"], meta["permission"], "read", fid, record=False):
                results.append(
                    f"{meta['file_name']} | owner={meta['owner']} | servers={','.join(sorted(servers))}"
                )
        logger.log_event(username, "SEARCH", keyword, "SUCCESS", f"matches={len(results)}")
        return results

    def list_files(self, session_id, owner=None):
        username = self._username(session_id)
        target = owner or username
        index = self._index()
        lines = []
        for meta in sorted(index.values(), key=lambda m: m.get("file_name", "")):
            if meta.get("owner") != target:
                continue
            if not self.storage.exists_anywhere(target, meta["file_id"]):
                continue
            if target != username and not check_permission(
                username, target, meta["permission"], "read", meta["file_id"], record=False
            ):
                continue
            distribution = ", ".join(
                f"{sid}={self.storage.replica_presence(sid, target, meta['file_id'])}"
                for sid in self.storage.server_ids
            )
            lines.append(
                f"{meta['file_name']} | permission={meta['permission']} | "
                f"size={meta.get('size', 0)} | replicas: {distribution}"
            )
        return lines

    def integrity(self, session_id):
        username = self._username(session_id)
        index = self._index()
        lines = []
        for fid in sorted(index):
            meta = index[fid]
            owner = meta["owner"]
            if not self.storage.exists_anywhere(owner, fid):
                lines.append(f"{fid} | MISSING | no replica found")
                continue
            try:
                with self._file_lock(fid):
                    data, statuses = self.storage.fetch_valid(owner, fid, meta.get("sha256"))
                    repaired = []
                    if data is None:
                        status = "UNRECOVERABLE"
                    elif any(v != "ok" for v in statuses.values()):
                        repaired = self.storage.repair(owner, fid, data, statuses)
                        status = "RECOVERED" if repaired else "DEGRADED"
                    else:
                        status = "CONSISTENT"
            except FSError as exc:
                lines.append(f"{fid} | BUSY | {exc}")
                continue
            replica_text = ", ".join(f"{sid}={statuses[sid]}" for sid in self.storage.server_ids)
            line = f"{fid} | {status} | replicas: {replica_text}"
            if repaired:
                line += f" | repaired: {', '.join(repaired)}"
                logger.log_event(username, "RECOVER_REPLICA", fid, "SUCCESS", f"servers={','.join(repaired)}")
            lines.append(line)
        logger.log_event(username, "INTEGRITY_CHECK", "-", "SUCCESS", f"files={len(lines)}")
        return lines

    # ----- system --------------------------------------------------------

    def status(self):
        index = self._index()
        max_clients = int(self.system_config["max_clients"])
        lines = [f"Active Sessions: {self.sessions.active_count()} / {max_clients}", "Storage servers:"]
        for sid in self.storage.server_ids:
            state = "online" if self.storage.is_healthy(sid) else "offline"
            lines.append(f"  {sid}: {state} ({self.storage.server_root(sid)})")
        lines.append("File distribution:")
        for sid in self.storage.server_ids:
            count = sum(
                1 for meta in index.values()
                if self.storage.replica_presence(sid, meta["owner"], meta["file_id"]) == "stored"
            )
            lines.append(f"  {sid}: {count} replica(s)")
        total = sum(1 for meta in index.values() if self.storage.exists_anywhere(meta["owner"], meta["file_id"]))
        lines.append(f"Total files: {total}")
        return lines

    def config_summary(self):
        return [
            f"Storage server count: {len(self.storage.server_ids)}",
            f"Maximum client count: {self.system_config['max_clients']}",
            f"Cache capacity limit: {self.system_config['cache_size']} files per client",
            f"Operation timeout threshold: {self.system_config['operation_timeout']} seconds",
        ]

    def init_system(self):
        config.ensure_layout()
        logger.log_event("system", "INIT", "-", "SUCCESS")

    def cleanup_system(self):
        for directory in (config.SERVERS_DIR, config.CLIENTS_DIR, config.LOGS_DIR):
            if not os.path.isdir(directory):
                continue
            for entry in os.listdir(directory):
                path = os.path.join(directory, entry)
                if os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        config.ensure_layout()
        logger.log_event("system", "CLEANUP", "-", "SUCCESS")
