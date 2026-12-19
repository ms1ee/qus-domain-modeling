"""Storage server access, replication, health checks and recovery.

Replicas live in servers/<server>/<owner>/<owner>_<name>.
"""
import hashlib
import os

from distributed_fs import config
from distributed_fs.errors import FSError


def sha256_bytes(data):
    """Return the hex SHA-256 digest of data."""
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    """Manages the storage server directories and their replicas."""

    def __init__(self, servers):
        self.servers = list(servers)

    def root(self, server):
        return os.path.join(config.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.root(server), owner, file_id)

    def is_online(self, server):
        """Health check: a server is online when its directory is accessible."""
        root = self.root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def server_status(self):
        return {s: ("ONLINE" if self.is_online(s) else "OFFLINE") for s in self.servers}

    def ensure_servers(self):
        for server in self.servers:
            os.makedirs(self.root(server), exist_ok=True)

    @staticmethod
    def _read_raw(path):
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return None

    @staticmethod
    def _write_raw(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)

    def replica_state(self, server, owner, file_id, checksum):
        """Return OK, MISSING, CORRUPT or OFFLINE for one replica."""
        if not self.is_online(server):
            return "OFFLINE"
        data = self._read_raw(self.replica_path(server, owner, file_id))
        if data is None:
            return "MISSING"
        if sha256_bytes(data) != checksum:
            return "CORRUPT"
        return "OK"

    def replica_states(self, owner, file_id, checksum):
        return {s: self.replica_state(s, owner, file_id, checksum) for s in self.servers}

    def write_replicas(self, owner, file_id, data):
        """Synchronously write data to every online storage server."""
        written = []
        for server in self.servers:
            if not self.is_online(server):
                continue
            try:
                self._write_raw(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_valid(self, owner, file_id, checksum):
        """Return the content of the first replica matching the checksum, or None."""
        for server in self.servers:
            if not self.is_online(server):
                continue
            data = self._read_raw(self.replica_path(server, owner, file_id))
            if data is not None and sha256_bytes(data) == checksum:
                return data
        return None

    def recover(self, owner, file_id, checksum):
        """Restore storage servers and rebuild missing or corrupt replicas.

        Returns the list of servers whose replica was rebuilt.
        """
        self.ensure_servers()
        good = self.read_valid(owner, file_id, checksum)
        if good is None:
            return []
        recovered = []
        for server in self.servers:
            path = self.replica_path(server, owner, file_id)
            current = self._read_raw(path)
            if current is None or sha256_bytes(current) != checksum:
                self._write_raw(path, good)
                recovered.append(server)
        return recovered

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass
