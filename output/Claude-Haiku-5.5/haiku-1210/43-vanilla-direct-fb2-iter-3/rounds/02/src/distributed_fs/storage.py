"""Storage servers, replication, health checks, recovery and metadata."""
import os
import time

from distributed_fs.config import METADATA_FILE, SERVERS_DIR
from distributed_fs.errors import FSError
from distributed_fs.locking import named_lock
from distributed_fs.utils import atomic_write_bytes, atomic_write_json, read_json, sha256_bytes


class StorageNode:
    """One storage server directory: servers/<name>/<owner>/<file_id>."""

    def __init__(self, name):
        self.name = name
        self.root = SERVERS_DIR / name

    def is_available(self):
        """Health check: the server directory exists and is accessible."""
        return self.root.is_dir() and os.access(str(self.root), os.R_OK | os.W_OK)

    def ensure_root(self):
        """Bring the server directory back if it has disappeared."""
        if self.is_available():
            return True
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        return self.is_available()

    def file_path(self, owner, file_id):
        return self.root / owner / file_id


class MetadataStore:
    """File metadata index kept in servers/metadata.json."""

    def __init__(self, path=METADATA_FILE):
        self.path = path

    def all(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        return self.all().get(file_id)

    def put(self, file_id, entry):
        with named_lock("metadata"):
            data = self.all()
            data[file_id] = entry
            atomic_write_json(self.path, data)

    def delete(self, file_id):
        with named_lock("metadata"):
            data = self.all()
            data.pop(file_id, None)
            atomic_write_json(self.path, data)


class StorageCluster:
    """Keeps every file replicated on all configured storage servers."""

    def __init__(self, server_names):
        self.nodes = [StorageNode(name) for name in server_names]

    def availability(self):
        return {node.name: node.is_available() for node in self.nodes}

    def presence(self, owner, file_id):
        """Map server name -> True when a usable copy of the file exists there."""
        return {
            node.name: node.is_available() and node.file_path(owner, file_id).is_file()
            for node in self.nodes
        }

    def write(self, owner, file_id, data):
        """Synchronously write the file to every reachable server."""
        written = []
        for node in self.nodes:
            if not node.ensure_root():
                continue
            try:
                atomic_write_bytes(node.file_path(owner, file_id), data)
                written.append(node.name)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _scan(self, owner, file_id, checksum):
        """Return (per-server states, verified content or None)."""
        states = {}
        good = None
        for node in self.nodes:
            if not node.is_available():
                states[node.name] = "UNAVAILABLE"
                continue
            path = node.file_path(owner, file_id)
            try:
                data = path.read_bytes()
            except FileNotFoundError:
                states[node.name] = "MISSING"
                continue
            except OSError:
                states[node.name] = "UNAVAILABLE"
                continue
            if sha256_bytes(data) == checksum:
                states[node.name] = "OK"
                if good is None:
                    good = data
            else:
                states[node.name] = "CORRUPTED"
        return states, good

    def _repair(self, owner, file_id, states, good):
        """Rewrite every replica that is not OK using the verified copy."""
        repaired = []
        for node in self.nodes:
            if states.get(node.name) == "OK":
                continue
            if not node.ensure_root():
                continue
            try:
                atomic_write_bytes(node.file_path(owner, file_id), good)
                repaired.append(node.name)
            except OSError:
                continue
        return repaired

    def read(self, owner, file_id, checksum):
        """Return (content bytes, list of replicas restored during the read)."""
        states, good = self._scan(owner, file_id, checksum)
        if good is None:
            raise FSError("File data is unavailable or corrupted.")
        repaired = []
        if any(state != "OK" for state in states.values()):
            repaired = self._repair(owner, file_id, states, good)
        return good, repaired

    def verify_and_repair(self, owner, file_id, checksum):
        start = time.monotonic()
        before, good = self._scan(owner, file_id, checksum)
        if good is None:
            return {"status": "LOST", "before": before, "after": before,
                    "repaired": [], "elapsed": 0.0}
        repaired = []
        if any(state != "OK" for state in before.values()):
            repaired = self._repair(owner, file_id, before, good)
        after = self._scan(owner, file_id, checksum)[0] if repaired else before
        if all(state == "OK" for state in before.values()):
            status = "CONSISTENT"
        elif all(state == "OK" for state in after.values()):
            status = "REPAIRED"
        else:
            status = "DEGRADED"
        return {"status": status, "before": before, "after": after,
                "repaired": repaired,
                "elapsed": round(time.monotonic() - start, 3)}

    def delete(self, owner, file_id):
        for node in self.nodes:
            try:
                os.remove(node.file_path(owner, file_id))
            except OSError:
                pass
