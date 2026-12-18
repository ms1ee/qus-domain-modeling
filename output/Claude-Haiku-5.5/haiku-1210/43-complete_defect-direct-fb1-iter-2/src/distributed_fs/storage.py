"""Storage cluster: replica placement, checksums, health checks and recovery.

Each file ``{owner}_{name}`` is stored as two replicas, one in every storage
server directory: ``servers/server{id}/{owner}/{owner}_{name}``. Metadata
(owner, name, size, checksum, replica locations) is kept in
``servers/metadata.json``.
"""

import hashlib
import os
import time

from distributed_fs import jsonstore, settings
from distributed_fs.errors import FSError


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


class StorageCluster:
    def __init__(self, system_config):
        servers = system_config.get("storage_servers") or list(settings.SERVER_NAMES)
        self.servers = [str(server) for server in servers]
        self.lock_timeout = float(system_config.get("operation_timeout", 30))
        self.max_total_storage = int(system_config.get("max_total_storage", 100 * 1024 * 1024))
        self.replica_count = min(settings.REPLICA_COUNT, len(self.servers))

    # ----- paths and health -------------------------------------------------

    def server_root(self, server):
        return os.path.join(settings.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_root(server), owner, file_id)

    def is_server_online(self, server):
        """Health check: the server directory must exist and be accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def server_status(self):
        return {s: ("ONLINE" if self.is_server_online(s) else "OFFLINE") for s in self.servers}

    def total_usage(self):
        total = 0
        for dirpath, _, filenames in os.walk(settings.SERVERS_DIR):
            for filename in filenames:
                try:
                    total += os.path.getsize(os.path.join(dirpath, filename))
                except OSError:
                    pass
        return total

    # ----- metadata ---------------------------------------------------------

    def _meta_lock(self):
        return jsonstore.FileLock(
            os.path.join(settings.TEMP_DIR, "metadata.lock"), timeout=self.lock_timeout
        )

    def all_meta(self):
        data = jsonstore.read_json(settings.METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_meta(self, file_id):
        return self.all_meta().get(file_id)

    def _update_meta(self, file_id, info):
        """Set (or remove, when info is None) a metadata record."""
        with self._meta_lock():
            data = self.all_meta()
            if info is None:
                data.pop(file_id, None)
            else:
                data[file_id] = info
            jsonstore.write_json(settings.METADATA_FILE, data)

    def _patch_meta(self, file_id, updates):
        with self._meta_lock():
            data = self.all_meta()
            if file_id in data:
                data[file_id].update(updates)
                jsonstore.write_json(settings.METADATA_FILE, data)

    # ----- content operations -----------------------------------------------

    def store(self, file_id, owner, name, data, created=None):
        """Synchronously write ``data`` to every available replica."""
        if self.total_usage() + len(data) * self.replica_count > self.max_total_storage:
            raise FSError("Storage space limit (100MB) exceeded.")
        written = []
        for server in self.servers:
            if not self.is_server_online(server):
                continue
            jsonstore.write_bytes(self.replica_path(server, owner, file_id), data)
            written.append(server)
        if not written:
            raise FSError("No storage server is available.")

        now = _now()
        with self._meta_lock():
            meta_all = self.all_meta()
            old = meta_all.get(file_id, {})
            info = {
                "owner": owner,
                "name": name,
                "created": created or old.get("created") or now,
                "modified": now,
                "size": len(data),
                "checksum": _sha256(data),
                "replicas": written,
            }
            meta_all[file_id] = info
            jsonstore.write_json(settings.METADATA_FILE, meta_all)
        return info

    def read_content(self, file_id):
        """Return the verified content of a file, recovering replicas if needed."""
        meta = self.get_meta(file_id)
        if meta is None:
            raise FSError("File not found.")
        statuses = self.replica_status(file_id)
        if not self._all_ok(statuses):
            self.recover_file(file_id)
            statuses = self.replica_status(file_id)
        for server in self.servers:
            if statuses.get(server) == "OK":
                try:
                    return jsonstore.read_bytes(self.replica_path(server, meta["owner"], file_id))
                except OSError as exc:
                    raise FSError(f"Unable to read file data: {exc}")
        raise FSError("File data is unavailable: no intact replica found.")

    def replica_status(self, file_id):
        """Return server -> OK | MISSING | CORRUPTED | UNAVAILABLE."""
        meta = self.get_meta(file_id)
        if not meta:
            return {}
        expected = meta.get("checksum")
        result = {}
        for server in self.servers:
            if not self.is_server_online(server):
                result[server] = "UNAVAILABLE"
                continue
            path = self.replica_path(server, meta["owner"], file_id)
            if not os.path.isfile(path):
                result[server] = "MISSING"
                continue
            try:
                data = jsonstore.read_bytes(path)
            except OSError:
                result[server] = "UNAVAILABLE"
                continue
            result[server] = "OK" if _sha256(data) == expected else "CORRUPTED"
        return result

    def _all_ok(self, statuses):
        return bool(statuses) and len(statuses) == len(self.servers) and all(
            value == "OK" for value in statuses.values()
        )

    def is_consistent(self, file_id):
        return self._all_ok(self.replica_status(file_id))

    def recover_file(self, file_id):
        """Restore missing or corrupted replicas from an intact copy."""
        meta = self.get_meta(file_id)
        if meta is None:
            return ["File not found in metadata."]
        owner = meta["owner"]
        statuses = self.replica_status(file_id)
        good = [s for s in self.servers if statuses.get(s) == "OK"]
        if not good:
            return [f"{file_id}: unrecoverable, no intact replica available."]
        data = jsonstore.read_bytes(self.replica_path(good[0], owner, file_id))
        restored = set(good)
        messages = []
        for server in self.servers:
            if statuses.get(server) == "OK":
                continue
            root = self.server_root(server)
            if not os.path.isdir(root):
                os.makedirs(root, exist_ok=True)
            jsonstore.write_bytes(self.replica_path(server, owner, file_id), data)
            restored.add(server)
            messages.append(
                f"{file_id}: replica on {server} recovered from {good[0]} "
                f"(previous state: {statuses.get(server)})"
            )
        self._patch_meta(file_id, {"replicas": [s for s in self.servers if s in restored]})
        return messages

    def recover_all(self):
        messages = []
        for file_id in sorted(self.all_meta()):
            if not self.is_consistent(file_id):
                messages.extend(self.recover_file(file_id))
        return messages

    def delete_file(self, file_id):
        meta = self.get_meta(file_id)
        if meta is None:
            return
        for server in self.servers:
            path = self.replica_path(server, meta["owner"], file_id)
            try:
                os.remove(path)
            except OSError:
                pass
        self._update_meta(file_id, None)

    def search_servers(self, keyword):
        """Return file_id -> list of servers holding a replica whose name matches."""
        needle = keyword.lower()
        found = {}
        for server in self.servers:
            root = self.server_root(server)
            try:
                owners = sorted(os.listdir(root))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for name in names:
                    if name.startswith(".") or not os.path.isfile(os.path.join(owner_dir, name)):
                        continue
                    if needle in name.lower():
                        found.setdefault(name, []).append(server)
        return found
