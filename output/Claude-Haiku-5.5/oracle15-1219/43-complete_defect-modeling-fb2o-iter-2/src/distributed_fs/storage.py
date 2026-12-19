"""Replicated storage on server directories with health checks and recovery."""

import os

from distributed_fs import settings
from distributed_fs.settings import checksum_bytes


class StorageError(Exception):
    """Raised when storage cannot satisfy a request."""


class StorageCluster:
    """Stores each file on every configured storage server: servers/<server>/<owner>/<owner>_<name>."""

    def __init__(self, server_names=None):
        names = list(server_names) if server_names else list(settings.SERVER_NAMES)
        self.server_names = names

    def server_root(self, server):
        return os.path.join(settings.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_root(server), owner, file_id)

    def is_healthy(self, server):
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("ONLINE" if self.is_healthy(s) else "OFFLINE") for s in self.server_names}

    def _read_replica(self, server, owner, file_id):
        try:
            with open(self.replica_path(server, owner, file_id), "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def _write_replica(self, server, owner, file_id, data):
        if not self.is_healthy(server):
            return False
        path = self.replica_path(server, owner, file_id)
        tmp = f"{path}.{os.getpid()}.tmp"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, path)
            return True
        except OSError:
            return False

    def replica_states(self, owner, file_id, checksum):
        """Return {server: OK|MISSING|CORRUPT|OFFLINE}."""
        states = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                states[server] = "OFFLINE"
                continue
            data = self._read_replica(server, owner, file_id)
            if data is None:
                states[server] = "MISSING"
            elif checksum_bytes(data) != checksum:
                states[server] = "CORRUPT"
            else:
                states[server] = "OK"
        return states

    def write_replicas(self, owner, file_id, data):
        """Synchronously write to all healthy servers. Returns the list of servers written."""
        written = [s for s in self.server_names if self._write_replica(s, owner, file_id, data)]
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def repair(self, owner, file_id, checksum):
        """Recover missing/corrupt replicas from a good copy. Returns the replica states."""
        states = self.replica_states(owner, file_id, checksum)
        good = [s for s in self.server_names if states[s] == "OK"]
        if not good:
            return states
        data = self._read_replica(good[0], owner, file_id)
        if data is None:
            return states
        for server in self.server_names:
            if states[server] in ("MISSING", "CORRUPT"):
                if self._write_replica(server, owner, file_id, data):
                    states[server] = "OK"
        return states

    def read_verified(self, owner, file_id, checksum):
        """Read a verified copy, recovering broken replicas. Returns (data, ok_servers)."""
        states = self.repair(owner, file_id, checksum)
        good = [s for s in self.server_names if states[s] == "OK"]
        if not good:
            raise StorageError("No valid replica is available for this file.")
        data = self._read_replica(good[0], owner, file_id)
        if data is None or checksum_bytes(data) != checksum:
            raise StorageError("Replica content does not match its checksum.")
        return data, good

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass
