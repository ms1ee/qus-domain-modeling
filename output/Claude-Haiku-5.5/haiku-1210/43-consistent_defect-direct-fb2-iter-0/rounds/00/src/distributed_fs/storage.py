"""Storage server replica management (servers/server{id}/{owner}/{file_id})."""

import hashlib
import os

from distributed_fs.jsonio import write_bytes_atomic
from distributed_fs.paths import SERVERS_DIR


def checksum(data):
    """Return the SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class ReplicaStore:
    def __init__(self, server_names):
        self.servers = list(server_names)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def owner_dir(self, server, owner):
        return os.path.join(self.server_dir(server), owner)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.owner_dir(server, owner), file_id)

    def is_available(self, server):
        """Health check: the server directory exists and is accessible."""
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("online" if self.is_available(s) else "offline") for s in self.servers}

    def read_replica(self, server, owner, file_id):
        """Return replica bytes, or None if the replica is unavailable."""
        if not self.is_available(server):
            return None
        try:
            with open(self.replica_path(server, owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_replica(self, server, owner, file_id, data):
        """Write one replica; recreates the server/owner directories if needed."""
        try:
            os.makedirs(self.owner_dir(server, owner), exist_ok=True)
            write_bytes_atomic(self.replica_path(server, owner, file_id), data)
            return True
        except OSError:
            return False

    def write_replicas(self, owner, file_id, data):
        """Synchronously write to every available server; return written servers."""
        written = []
        for server in self.servers:
            if self.is_available(server) and self.write_replica(server, owner, file_id, data):
                written.append(server)
        return written

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def scan_locations(self):
        """Return mapping file_id -> list of servers physically holding it."""
        locations = {}
        for server in self.servers:
            base = self.server_dir(server)
            if not os.path.isdir(base):
                continue
            try:
                owners = os.listdir(base)
            except OSError:
                continue
            for owner in owners:
                owner_path = os.path.join(base, owner)
                if not os.path.isdir(owner_path):
                    continue
                try:
                    names = os.listdir(owner_path)
                except OSError:
                    continue
                for name in names:
                    if name.startswith("."):
                        continue
                    if os.path.isfile(os.path.join(owner_path, name)):
                        locations.setdefault(name, []).append(server)
        return locations
