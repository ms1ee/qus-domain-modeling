"""Storage servers: two replica directories, health checks, consistency and recovery.

Layout: servers/<server_id>/<owner>/<owner>_<name>        (content)
        servers/<server_id>/<owner>/<owner>_<name>.meta   (metadata JSON)
"""
import os

from distributed_fs.paths import SERVERS_DIR
from distributed_fs.utils import (FSError, atomic_write_bytes, file_id_for, now_iso,
                                  read_bytes, read_json, sha256_bytes, write_json)


class StorageServer:
    def __init__(self, server_id):
        self.server_id = server_id
        self.path = os.path.join(SERVERS_DIR, server_id)

    def health_status(self):
        if os.path.isdir(self.path) and os.access(self.path, os.R_OK | os.W_OK | os.X_OK):
            return "healthy"
        return "unavailable"

    def ensure_dir(self):
        os.makedirs(self.path, exist_ok=True)

    def data_path(self, owner, name):
        return os.path.join(self.path, owner, file_id_for(owner, name))

    def meta_path(self, owner, name):
        return self.data_path(owner, name) + ".meta"

    def iter_meta(self):
        try:
            owners = sorted(os.listdir(self.path))
        except OSError:
            return []
        metas = []
        for owner in owners:
            owner_dir = os.path.join(self.path, owner)
            if not os.path.isdir(owner_dir):
                continue
            try:
                entries = sorted(os.listdir(owner_dir))
            except OSError:
                continue
            for entry in entries:
                if not entry.endswith(".meta"):
                    continue
                meta = read_json(os.path.join(owner_dir, entry))
                if isinstance(meta, dict) and {"file_id", "owner", "name"} <= set(meta):
                    metas.append(meta)
        return metas


class StorageCluster:
    def __init__(self, server_ids):
        self.servers = [StorageServer(sid) for sid in server_ids]

    def ensure_all_dirs(self):
        for server in self.servers:
            server.ensure_dir()

    def health_report(self):
        return {s.server_id: s.health_status() for s in self.servers}

    def distribution(self):
        """Map server_id -> sorted list of file identifiers stored on it."""
        return {s.server_id: sorted({m["file_id"] for m in s.iter_meta()}) for s in self.servers}

    def scan_files(self):
        """Map file_id -> metadata (merged across all servers)."""
        index = {}
        for server in self.servers:
            for meta in server.iter_meta():
                index.setdefault(meta["file_id"], meta)
        return index

    def load_meta(self, owner, name):
        for server in self.servers:
            meta = read_json(server.meta_path(owner, name))
            if isinstance(meta, dict):
                return meta
        return None

    def _valid_data(self, server, owner, name, expected):
        """Return (state, data). state: unavailable|missing|corrupted|consistent."""
        if server.health_status() != "healthy":
            return "unavailable", None
        data = read_bytes(server.data_path(owner, name))
        meta = read_json(server.meta_path(owner, name))
        if data is None or not isinstance(meta, dict):
            return "missing", None
        if expected is None or sha256_bytes(data) != expected or meta.get("sha256") != expected:
            return "corrupted", None
        return "consistent", data

    def replica_status(self, owner, name):
        meta = self.load_meta(owner, name)
        expected = meta.get("sha256") if meta else None
        return {s.server_id: self._valid_data(s, owner, name, expected)[0] for s in self.servers}

    def write_replicas(self, owner, name, content, created=None):
        """Synchronously write the content to every available storage server."""
        data = content.encode("utf-8")
        now = now_iso()
        meta = {
            "file_id": file_id_for(owner, name),
            "owner": owner,
            "name": name,
            "created": created or now,
            "modified": now,
            "size": len(data),
            "sha256": sha256_bytes(data),
            "replicas": [],
        }
        written = []
        for server in self.servers:
            try:
                server.ensure_dir()
                atomic_write_bytes(server.data_path(owner, name), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("Write failed: no storage server is available.")
        meta["replicas"] = [s.server_id for s in written]
        for server in written:
            try:
                write_json(server.meta_path(owner, name), meta)
            except OSError:
                pass
        return meta

    def read_content(self, owner, name):
        meta = self.load_meta(owner, name)
        if meta is None:
            raise FSError("File not found.")
        expected = meta.get("sha256")
        for server in self.servers:
            state, data = self._valid_data(server, owner, name, expected)
            if state == "consistent":
                return data.decode("utf-8", errors="replace")
        raise FSError("No valid replica is available for this file.")

    def delete_replicas(self, owner, name):
        for server in self.servers:
            for path in (server.data_path(owner, name), server.meta_path(owner, name)):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def ensure_redundancy(self, skip=None):
        """Detect unavailable/missing/corrupted replicas and recover them from a good copy.

        `skip(file_id)` may return True to leave a file alone (e.g. it is being written).
        Returns a list of human-readable messages describing recovery actions.
        """
        messages = []
        for fid, meta in sorted(self.scan_files().items()):
            if skip is not None and skip(fid):
                continue
            owner, name = meta["owner"], meta["name"]
            expected = meta.get("sha256")
            states = {}
            source = None
            source_data = None
            for server in self.servers:
                state, data = self._valid_data(server, owner, name, expected)
                states[server.server_id] = state
                if state == "consistent" and source is None:
                    source, source_data = server, data
            if source is None:
                messages.append(f"{fid}: no valid replica available, recovery impossible")
                continue
            for server in self.servers:
                state = states[server.server_id]
                if state == "consistent":
                    continue
                try:
                    server.ensure_dir()
                    atomic_write_bytes(server.data_path(owner, name), source_data)
                    write_json(server.meta_path(owner, name), meta)
                except OSError as exc:
                    messages.append(f"{fid}: recovery on {server.server_id} failed ({exc})")
                    continue
                messages.append(f"{fid}: replica on {server.server_id} recovered "
                                f"from {source.server_id} (was {state})")
        return messages
