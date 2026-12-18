"""Storage server abstraction: replica placement and health checks."""
import hashlib
import os

from distributed_fs import paths
from distributed_fs.config import atomic_write


def checksum(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class StorageServer:
    """A storage server backed by servers/<server_id>/ directory."""

    def __init__(self, server_id):
        self.server_id = server_id
        self.directory_path = os.path.join(paths.SERVERS_DIR, server_id)

    def health_status(self):
        if os.path.isdir(self.directory_path) and os.access(self.directory_path, os.W_OK):
            return "ONLINE"
        return "OFFLINE"

    def replica_path(self, owner, key):
        return os.path.join(self.directory_path, owner, key)

    def has_replica(self, owner, key):
        return os.path.isfile(self.replica_path(owner, key))

    def read_replica(self, owner, key):
        try:
            with open(self.replica_path(owner, key), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_replica(self, owner, key, data):
        atomic_write(self.replica_path(owner, key), data)

    def delete_replica(self, owner, key):
        try:
            os.remove(self.replica_path(owner, key))
        except OSError:
            pass

    def list_replicas(self):
        """Return sorted (owner, key) pairs found in this server's directory."""
        result = []
        if not os.path.isdir(self.directory_path):
            return result
        for owner in sorted(os.listdir(self.directory_path)):
            owner_dir = os.path.join(self.directory_path, owner)
            if not os.path.isdir(owner_dir):
                continue
            for key in sorted(os.listdir(owner_dir)):
                if key.startswith(".tmp_"):
                    continue
                if os.path.isfile(os.path.join(owner_dir, key)):
                    result.append((owner, key))
        return result
