"""Storage servers: replica placement, health monitoring and replica recovery."""
import os

from distributed_fs.paths import SERVERS_DIR
from distributed_fs.utils import read_bytes, sha256_bytes, write_bytes_atomic


class StorageCluster:
    """Replicated storage over the server directories servers/<server>/<owner>/<owner>_<name>."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, ident):
        return os.path.join(SERVERS_DIR, server, owner, ident)

    def is_online(self, server):
        """Health check: the server directory exists and is accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def online_servers(self):
        return [s for s in self.server_names if self.is_online(s)]

    def find_owners(self):
        owners = set()
        for server in self.server_names:
            if not self.is_online(server):
                continue
            root = self.server_root(server)
            for entry in os.listdir(root):
                if os.path.isdir(os.path.join(root, entry)):
                    owners.add(entry)
        return sorted(owners)

    def list_idents(self, owner):
        idents = set()
        for server in self.server_names:
            if not self.is_online(server):
                continue
            folder = os.path.join(self.server_root(server), owner)
            if not os.path.isdir(folder):
                continue
            for entry in os.listdir(folder):
                if not entry.endswith(".tmp") and os.path.isfile(os.path.join(folder, entry)):
                    idents.add(entry)
        return sorted(idents)

    def locate(self, owner, ident):
        return [
            s for s in self.server_names
            if self.is_online(s) and os.path.isfile(self.replica_path(s, owner, ident))
        ]

    def read_replica(self, server, owner, ident):
        try:
            return read_bytes(self.replica_path(server, owner, ident))
        except OSError:
            return None

    def read_valid(self, owner, ident, expected_sha):
        """Return content from the first online replica matching expected_sha (any if None)."""
        for server in self.online_servers():
            data = self.read_replica(server, owner, ident)
            if data is None:
                continue
            if expected_sha is None or sha256_bytes(data) == expected_sha:
                return data
        return None

    def write_replicas(self, owner, ident, data):
        """Synchronously write the content to every online server. Returns written servers."""
        written = []
        for server in self.online_servers():
            try:
                write_bytes_atomic(self.replica_path(server, owner, ident), data)
                written.append(server)
            except OSError:
                continue
        return written

    def remove_replicas(self, owner, ident):
        removed = []
        for server in self.online_servers():
            path = self.replica_path(server, owner, ident)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed.append(server)
                except OSError:
                    pass
        return removed

    def replica_states(self, owner, ident, expected_sha):
        states = {}
        for server in self.server_names:
            if not self.is_online(server):
                states[server] = "OFFLINE"
                continue
            data = self.read_replica(server, owner, ident)
            if data is None:
                states[server] = "MISSING"
            elif expected_sha is not None and sha256_bytes(data) != expected_sha:
                states[server] = "CORRUPT"
            else:
                states[server] = "OK"
        return states

    def repair(self, owner, ident, expected_sha):
        """Recover missing or corrupted replicas from a valid copy. Returns repaired servers."""
        source = self.read_valid(owner, ident, expected_sha)
        if source is None:
            return []
        digest = sha256_bytes(source)
        recovered = []
        for server in self.online_servers():
            current = self.read_replica(server, owner, ident)
            if current is None or sha256_bytes(current) != digest:
                try:
                    write_bytes_atomic(self.replica_path(server, owner, ident), source)
                    recovered.append(server)
                except OSError:
                    pass
        return recovered

    def count_files(self, server):
        root = self.server_root(server)
        if not os.path.isdir(root):
            return 0
        total = 0
        for owner in os.listdir(root):
            folder = os.path.join(root, owner)
            if os.path.isdir(folder):
                total += sum(
                    1 for entry in os.listdir(folder)
                    if not entry.endswith(".tmp") and os.path.isfile(os.path.join(folder, entry))
                )
        return total
