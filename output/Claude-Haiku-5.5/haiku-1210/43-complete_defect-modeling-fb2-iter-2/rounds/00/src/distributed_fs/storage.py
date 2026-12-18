"""Storage servers: replica placement, health checks, verification and recovery.

Each file is stored on every configured storage server under
servers/<server>/<owner>/<owner>_<name>. A replica is consistent when its
SHA-256 matches the checksum recorded in the file metadata.
"""

import os

from distributed_fs.errors import DFSError
from distributed_fs.fsutil import checksum, read_bytes, write_bytes_atomic
from distributed_fs.settings import SERVERS_DIR, STORAGE_SERVER_NAMES


class StorageManager:
    def __init__(self, server_names=None):
        self.servers = list(server_names or STORAGE_SERVER_NAMES)

    @staticmethod
    def server_root(server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, key):
        return os.path.join(SERVERS_DIR, server, owner, key)

    def is_online(self, server):
        """Health check: the server directory exists and is accessible."""
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def server_status(self):
        return {server: ("ONLINE" if self.is_online(server) else "OFFLINE") for server in self.servers}

    def write_replicas(self, owner, key, data):
        """Synchronously write the replica to every reachable server; return their names."""
        written = []
        for server in self.servers:
            try:
                write_bytes_atomic(self.replica_path(server, owner, key), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise DFSError("Storage unavailable: could not write any replica.")
        return written

    def _scan(self, owner, key, expected):
        statuses = {}
        payloads = {}
        for server in self.servers:
            if not self.is_online(server):
                statuses[server] = "UNAVAILABLE"
                continue
            path = self.replica_path(server, owner, key)
            if not os.path.isfile(path):
                statuses[server] = "MISSING"
                continue
            try:
                data = read_bytes(path)
            except OSError:
                statuses[server] = "UNAVAILABLE"
                continue
            if checksum(data) == expected:
                statuses[server] = "OK"
                payloads[server] = data
            else:
                statuses[server] = "CORRUPT"
        return statuses, payloads

    def check_replicas(self, owner, key, expected):
        """Return {server: OK|MISSING|CORRUPT|UNAVAILABLE} for a file."""
        statuses, _ = self._scan(owner, key, expected)
        return statuses

    def ensure_consistent(self, owner, key, expected, repair=True):
        """Locate a good copy and optionally rebuild bad replicas from it.

        Returns (data_bytes_or_None, statuses, repaired_servers).
        """
        statuses, payloads = self._scan(owner, key, expected)
        good = None
        for server in self.servers:
            if server in payloads:
                good = payloads[server]
                break
        if good is None or not repair:
            return good, statuses, []
        repaired = []
        for server in self.servers:
            if statuses[server] == "OK":
                continue
            try:
                write_bytes_atomic(self.replica_path(server, owner, key), good)
                statuses[server] = "REPAIRED"
                repaired.append(server)
            except OSError:
                pass
        return good, statuses, repaired

    def remove_replicas(self, owner, key):
        for server in self.servers:
            path = self.replica_path(server, owner, key)
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass

    def stored_index(self):
        """Return {file_key: [servers holding a replica]} by scanning the server directories."""
        index = {}
        for server in self.servers:
            root = self.server_root(server)
            if not os.path.isdir(root):
                continue
            for owner in sorted(os.listdir(root)):
                owner_dir = os.path.join(root, owner)
                if owner.startswith(".") or not os.path.isdir(owner_dir):
                    continue
                for name in sorted(os.listdir(owner_dir)):
                    if name.startswith(".") or not os.path.isfile(os.path.join(owner_dir, name)):
                        continue
                    index.setdefault(name, []).append(server)
        return index
