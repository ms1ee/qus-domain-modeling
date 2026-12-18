"""Storage servers with two-way replication, health checks and recovery.

Replica layout: servers/<server>/<owner>/<owner>_<name>
Metadata:       servers/metadata.json
"""
import hashlib
import os
import time

from .config import METADATA_FILE, SERVERS_DIR, FSError, read_json, write_json
from .locks import FileLock


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    def __init__(self, server_names, timeout):
        self.server_names = list(server_names)
        self.timeout = float(timeout)

    # ----- health and paths -----
    def server_path(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_healthy(self, server):
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def server_status(self):
        return {
            s: {"status": "UP" if self.is_healthy(s) else "DOWN",
                "path": self.server_path(s)}
            for s in self.server_names
        }

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_path(server), owner, file_id)

    # ----- metadata -----
    def metadata_lock(self):
        return FileLock("metadata", timeout=self.timeout)

    def load_metadata(self):
        return read_json(METADATA_FILE, {})

    def save_metadata(self, metas):
        write_json(METADATA_FILE, metas)

    def get_meta(self, file_id):
        meta = self.load_metadata().get(file_id)
        if meta is None:
            raise FSError("File not found.")
        return meta

    # ----- replica I/O -----
    @staticmethod
    def _read_bytes(path):
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    def _write_replica(self, server, owner, file_id, data):
        path = self.replica_path(server, owner, file_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)

    def replica_states(self, meta):
        """Return {server: OK|MISSING|CORRUPT|DOWN} for a file."""
        states = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                states[server] = "DOWN"
                continue
            data = self._read_bytes(
                self.replica_path(server, meta["owner"], meta["file_id"]))
            if data is None:
                states[server] = "MISSING"
            elif sha256_bytes(data) != meta["checksum"]:
                states[server] = "CORRUPT"
            else:
                states[server] = "OK"
        return states

    def write_replicas(self, meta, data):
        """Synchronously write content to every available server."""
        healthy = [s for s in self.server_names if self.is_healthy(s)]
        if not healthy:
            raise FSError("No storage server is available.")
        for server in healthy:
            self._write_replica(server, meta["owner"], meta["file_id"], data)
        meta["size"] = len(data)
        meta["checksum"] = sha256_bytes(data)
        meta["modified"] = time.time()
        return meta

    def create_file(self, owner, file_id, name):
        meta = {
            "file_id": file_id,
            "owner": owner,
            "name": name,
            "size": 0,
            "checksum": sha256_bytes(b""),
            "created": time.time(),
            "modified": time.time(),
        }
        self.write_replicas(meta, b"")
        return meta

    def repair(self, meta):
        """Recover missing or corrupt replicas from a good copy.

        Returns (repaired_servers, states_after_repair).
        """
        states = self.replica_states(meta)
        source = next((s for s in self.server_names if states[s] == "OK"), None)
        repaired = []
        if source is None:
            return repaired, states
        data = self._read_bytes(
            self.replica_path(source, meta["owner"], meta["file_id"]))
        if data is None:
            return repaired, self.replica_states(meta)
        for server in self.server_names:
            if states[server] in ("MISSING", "CORRUPT"):
                try:
                    self._write_replica(server, meta["owner"],
                                        meta["file_id"], data)
                except OSError:
                    continue
                states[server] = "OK"
                repaired.append(server)
        return repaired, states

    def read_text(self, file_id):
        meta = self.get_meta(file_id)
        if any(st in ("MISSING", "CORRUPT")
               for st in self.replica_states(meta).values()):
            with self.metadata_lock():
                meta = self.get_meta(file_id)
                self.repair(meta)
        for server in self.server_names:
            data = self._read_bytes(
                self.replica_path(server, meta["owner"], file_id))
            if data is not None and sha256_bytes(data) == meta["checksum"]:
                return data.decode("utf-8", errors="replace")
        raise FSError("File data is unavailable on all replicas.")

    def delete_replicas(self, meta):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, meta["owner"],
                                            meta["file_id"]))
            except OSError:
                pass
