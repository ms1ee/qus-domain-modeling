"""Storage servers: replica placement, health monitoring and raw replica I/O."""

import os

from distributed_fs.paths import SERVER_NAMES, SERVERS_DIR

HEALTHY = "HEALTHY"
UNAVAILABLE = "UNAVAILABLE"

REPLICA_OK = "OK"
REPLICA_MISSING = "MISSING"
REPLICA_CORRUPT = "CORRUPT"
REPLICA_UNAVAILABLE = "UNAVAILABLE"


class StorageServer:
    def __init__(self, name):
        self.name = name
        self.path = os.path.join(SERVERS_DIR, name)

    def health(self):
        """Directory accessibility check used to simulate node health monitoring."""
        if os.path.isdir(self.path) and os.access(self.path, os.R_OK | os.W_OK):
            return HEALTHY
        return UNAVAILABLE

    def replica_path(self, owner, key):
        return os.path.join(self.path, owner, key)

    def exists(self, owner, key):
        return self.health() == HEALTHY and os.path.isfile(self.replica_path(owner, key))

    def read_bytes(self, owner, key):
        """Return replica bytes, or None if the server or the replica is unavailable."""
        if self.health() != HEALTHY:
            return None
        try:
            with open(self.replica_path(owner, key), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_bytes(self, owner, key, data):
        if self.health() != HEALTHY:
            raise OSError(f"{self.name} is unavailable")
        owner_dir = os.path.join(self.path, owner)
        os.makedirs(owner_dir, exist_ok=True)
        path = self.replica_path(owner, key)
        tmp_path = path + ".tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def delete(self, owner, key):
        if self.health() != HEALTHY:
            return
        try:
            os.remove(self.replica_path(owner, key))
        except FileNotFoundError:
            pass


class StorageCluster:
    """The fixed set of storage servers (two replicas per file)."""

    def __init__(self, names=SERVER_NAMES):
        self.servers = [StorageServer(name) for name in names]

    def get(self, name):
        for server in self.servers:
            if server.name == name:
                return server
        return None
