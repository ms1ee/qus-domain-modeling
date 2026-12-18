"""Storage server access and replica management.

Each file is replicated to every server in the replica set under
servers/<server>/<owner>/<owner>_<file_name>.
"""
import hashlib
import os

from distributed_fs.paths import SERVERS_DIR


def checksum_of(data):
    """Return the SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    """Manages the storage server directories and replica files."""

    def __init__(self, server_names, replica_count=2):
        self.server_names = list(server_names)
        count = max(1, min(int(replica_count), len(self.server_names)))
        self.replica_servers = self.server_names[:count]

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, key):
        return os.path.join(self.server_root(server), owner, key)

    def ensure_servers(self):
        """Make sure every storage server directory exists."""
        for server in self.server_names:
            os.makedirs(self.server_root(server), exist_ok=True)

    def health(self, server):
        """Return True if the server directory exists and is accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def write_replica(self, server, owner, key, data):
        """Atomically write data to one replica. Returns True on success."""
        if not self.health(server):
            return False
        path = self.replica_path(server, owner, key)
        tmp_path = path + ".tmp"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def read_replica(self, server, owner, key):
        """Return replica bytes, or None when missing or unreadable."""
        try:
            with open(self.replica_path(server, owner, key), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def remove_replica(self, server, owner, key):
        try:
            os.remove(self.replica_path(server, owner, key))
        except OSError:
            pass

    def replica_exists(self, server, owner, key):
        return os.path.isfile(self.replica_path(server, owner, key))
