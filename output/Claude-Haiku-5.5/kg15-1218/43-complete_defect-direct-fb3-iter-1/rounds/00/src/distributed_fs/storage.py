"""Storage servers: replica placement, health checks and checksums.

Each file is stored on every storage server that is online, under
``servers/<server>/<owner>/<owner>_<name>``.
"""

import hashlib
import os

from distributed_fs import paths


def checksum(data):
    """Return the SHA-256 hex digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    """Access to the storage server directories."""

    def __init__(self, servers=paths.SERVER_NAMES):
        self.servers = tuple(servers)

    def is_online(self, server):
        """Health check: a server is online when its directory is accessible."""
        directory = paths.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def replica_path(self, server, owner, key):
        return os.path.join(paths.server_dir(server), owner, key)

    def replica_status(self, server, owner, key):
        """Return OFFLINE, MISSING or OK for one replica."""
        if not self.is_online(server):
            return "OFFLINE"
        return "OK" if os.path.isfile(self.replica_path(server, owner, key)) else "MISSING"

    def read_bytes(self, server, owner, key):
        try:
            with open(self.replica_path(server, owner, key), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_replica(self, server, owner, key, data):
        """Write one replica atomically. Returns True on success."""
        if not self.is_online(server):
            return False
        path = self.replica_path(server, owner, key)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
            return True
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            return False

    def write_all(self, owner, key, data):
        """Synchronously write the data to every online server."""
        return [s for s in self.servers if self.write_replica(s, owner, key, data)]

    def delete_all(self, owner, key):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, key))
            except OSError:
                pass

    def existing(self, owner, key):
        """Return the online servers that currently hold the file."""
        return [s for s in self.servers
                if self.is_online(s) and os.path.isfile(self.replica_path(s, owner, key))]
