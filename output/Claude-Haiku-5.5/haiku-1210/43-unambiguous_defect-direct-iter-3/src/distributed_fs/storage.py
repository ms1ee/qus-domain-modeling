"""Storage servers: replica placement, health monitoring and recovery.

Each file is stored as a replica on every storage server:
    servers/<server>/<owner>/<file_id>
Writes are synchronous: all reachable replicas are written before returning.
"""

import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVERS_DIR, TMP_PREFIX, atomic_write_bytes


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    def __init__(self, servers):
        self.servers = list(servers)

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_available(self, server):
        """Health check: the server directory exists and is accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {server: self.is_available(server) for server in self.servers}

    @staticmethod
    def _read(path):
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def write(self, owner, file_id, data):
        """Write ``data`` to every reachable server. Returns the written servers."""
        written = []
        for server in self.servers:
            try:
                atomic_write_bytes(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_good(self, owner, file_id, expected_sha):
        """Return the content of the first replica matching ``expected_sha``."""
        for server in self.servers:
            data = self._read(self.replica_path(server, owner, file_id))
            if data is not None and sha256_bytes(data) == expected_sha:
                return data
        return None

    def replica_states(self, owner, file_id, expected_sha):
        """Return {server: ok|missing|unavailable|corrupt} for one file."""
        states = {}
        for server in self.servers:
            data = self._read(self.replica_path(server, owner, file_id))
            if data is None:
                states[server] = "missing" if self.is_available(server) else "unavailable"
            elif sha256_bytes(data) != expected_sha:
                states[server] = "corrupt"
            else:
                states[server] = "ok"
        return states

    def recover(self, owner, file_id, expected_sha):
        """Rebuild missing or corrupt replicas from a good copy.

        Unavailable server directories are recreated. Returns the list of
        servers whose replica was repaired.
        """
        good = self.read_good(owner, file_id, expected_sha)
        if good is None:
            return []
        repaired = []
        for server in self.servers:
            path = self.replica_path(server, owner, file_id)
            data = self._read(path)
            if data is not None and sha256_bytes(data) == expected_sha:
                continue
            try:
                atomic_write_bytes(path, good)
                repaired.append(server)
            except OSError:
                continue
        return repaired

    def delete(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def scan(self):
        """Scan all server directories. Returns {file_id: [servers holding it]}."""
        found = {}
        for server in self.servers:
            root = self.server_root(server)
            if not os.path.isdir(root):
                continue
            try:
                owners = os.listdir(root)
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = os.listdir(owner_dir)
                except OSError:
                    continue
                for name in names:
                    if name.startswith(TMP_PREFIX):
                        continue
                    found.setdefault(name, []).append(server)
        return {key: sorted(value) for key, value in found.items()}
