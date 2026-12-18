"""Storage servers: replica placement, health checks, and recovery.

Each file is replicated to the storage server directories
servers/<server>/<owner>/<owner>_<name>. Only two storage servers exist in
this system, so the replica count is capped at two.
"""
import hashlib
import os

from distributed_fs import paths
from distributed_fs.jsonio import read_text, save_text


def checksum(content):
    """SHA-256 digest of text content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class StorageCluster:
    """Access to the storage server directories."""

    def __init__(self, server_names, replica_count):
        self.server_names = list(server_names)
        count = int(replica_count)
        self.replica_count = max(1, min(count, len(self.server_names)))

    def root(self, server):
        return paths.server_dir(server)

    def is_available(self, server):
        """Health check: the server directory exists and is accessible."""
        root = self.root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def replica_servers(self):
        """Servers that hold replicas of every file."""
        return self.server_names[: self.replica_count]

    def _path(self, server, owner, file_id):
        return os.path.join(self.root(server), owner, file_id)

    def replica_states(self, owner, file_id, expected_checksum):
        """Return {server: (state, content)} with state in ok/missing/corrupt/unavailable."""
        states = {}
        for server in self.replica_servers():
            if not self.is_available(server):
                states[server] = ("unavailable", None)
                continue
            path = self._path(server, owner, file_id)
            if not os.path.isfile(path):
                states[server] = ("missing", None)
                continue
            content = read_text(path)
            if content is None:
                states[server] = ("corrupt", None)
            elif checksum(content) != expected_checksum:
                states[server] = ("corrupt", content)
            else:
                states[server] = ("ok", content)
        return states

    def write_replica(self, server, owner, file_id, content):
        """Write one replica; return True on success."""
        if not self.is_available(server):
            return False
        path = self._path(server, owner, file_id)
        try:
            save_text(path, content)
            return True
        except OSError:
            return False

    def delete_replica(self, server, owner, file_id):
        """Remove one replica; return True if it is gone afterwards."""
        if not self.is_available(server):
            return False
        path = self._path(server, owner, file_id)
        try:
            if os.path.isfile(path):
                os.remove(path)
            return True
        except OSError:
            return False

    def repair(self, owner, file_id, expected_checksum):
        """Recover missing or corrupt replicas from a healthy copy.

        Returns (states, recovered_servers) where states has the same shape as
        replica_states() after the repair attempt.
        """
        states = self.replica_states(owner, file_id, expected_checksum)
        healthy = None
        for state, content in states.values():
            if state == "ok":
                healthy = content
                break
        recovered = []
        if healthy is None:
            return states, recovered
        for server, (state, _content) in list(states.items()):
            if state in ("missing", "corrupt"):
                if self.write_replica(server, owner, file_id, healthy):
                    states[server] = ("ok", healthy)
                    recovered.append(server)
        return states, recovered

    def scan(self):
        """Return {file_id: [servers holding it]} by scanning available servers."""
        located = {}
        for server in self.server_names:
            if not self.is_available(server):
                continue
            for _dirpath, _dirnames, filenames in os.walk(self.root(server)):
                for name in filenames:
                    if name.startswith(".tmp_"):
                        continue
                    located.setdefault(name, set()).add(server)
        return {file_id: sorted(servers) for file_id, servers in located.items()}
