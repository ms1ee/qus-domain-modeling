"""Storage server access: replica read/write, health checks and listing."""

import os

from distributed_fs import fsutil, paths


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = tuple(server_names)

    def root(self, server):
        return paths.server_path(server)

    def server_state(self, server):
        """Return 'online', 'failed' or 'missing' based on directory accessibility."""
        root = self.root(server)
        if not os.path.isdir(root):
            return "missing"
        if os.path.exists(os.path.join(root, paths.FAILURE_MARKER)):
            return "failed"
        if not os.access(root, os.R_OK | os.W_OK):
            return "failed"
        return "online"

    def is_available(self, server):
        return self.server_state(server) == "online"

    def available_servers(self):
        return [s for s in self.server_names if self.is_available(s)]

    def server_status(self):
        return {s: self.server_state(s) for s in self.server_names}

    def replica_path(self, server, owner, identifier):
        return os.path.join(self.root(server), owner, identifier)

    def replica_exists(self, server, owner, identifier):
        return (self.is_available(server)
                and os.path.isfile(self.replica_path(server, owner, identifier)))

    def read_replica(self, server, owner, identifier):
        if not self.is_available(server):
            return None
        try:
            with open(self.replica_path(server, owner, identifier), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_replica(self, server, owner, identifier, data):
        fsutil.write_bytes_atomic(self.replica_path(server, owner, identifier), data)

    def delete_replica(self, server, owner, identifier):
        if not self.is_available(server):
            return
        try:
            os.remove(self.replica_path(server, owner, identifier))
        except OSError:
            pass

    def list_files(self, server):
        """Return (owner, identifier) pairs of replicas stored on a server."""
        result = []
        if not self.is_available(server):
            return result
        root = self.root(server)
        for owner in sorted(os.listdir(root)):
            owner_dir = os.path.join(root, owner)
            if not os.path.isdir(owner_dir):
                continue
            for name in sorted(os.listdir(owner_dir)):
                full = os.path.join(owner_dir, name)
                if os.path.isfile(full) and not name.endswith(".tmp"):
                    result.append((owner, name))
        return result
