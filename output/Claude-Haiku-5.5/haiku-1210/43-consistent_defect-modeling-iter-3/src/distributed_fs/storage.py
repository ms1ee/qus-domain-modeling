"""Storage servers, replica placement, health checks and recovery."""

import hashlib
import os

from distributed_fs.paths import server_dir

STATE_OK = "OK"
STATE_MISSING = "MISSING"
STATE_CORRUPTED = "CORRUPTED"
STATE_SERVER_DOWN = "SERVER_DOWN"


def sha256_hex(data):
    """Return the SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    """Manages replicas at servers/<server>/<owner>/<owner>_<name>."""

    def __init__(self, server_names, replication_factor):
        self.server_names = list(server_names)
        factor = int(replication_factor)
        if 0 < factor <= len(self.server_names):
            self.replica_targets = self.server_names[:factor]
        else:
            self.replica_targets = list(self.server_names)

    def is_healthy(self, server):
        """A storage server is healthy when its directory is accessible."""
        directory = server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health_status(self):
        return {s: ("ONLINE" if self.is_healthy(s) else "OFFLINE") for s in self.server_names}

    def replica_path(self, server, owner, file_id):
        return os.path.join(server_dir(server), owner, file_id)

    def replica_exists(self, server, owner, file_id):
        return self.is_healthy(server) and os.path.isfile(self.replica_path(server, owner, file_id))

    def _read_bytes(self, server, owner, file_id):
        if not self.is_healthy(server):
            return None
        try:
            with open(self.replica_path(server, owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def _write_bytes(self, server, owner, file_id, data):
        if not self.is_healthy(server):
            return False
        path = self.replica_path(server, owner, file_id)
        tmp_path = path + ".tmp"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the data to every replica target. Returns written servers."""
        written = []
        for server in self.replica_targets:
            if self._write_bytes(server, owner, file_id, data):
                written.append(server)
        return written

    def remove_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def replica_states(self, owner, file_id, checksum):
        """Return the state of each replica target: OK, MISSING, CORRUPTED or SERVER_DOWN."""
        states = {}
        for server in self.replica_targets:
            if not self.is_healthy(server):
                states[server] = STATE_SERVER_DOWN
                continue
            data = self._read_bytes(server, owner, file_id)
            if data is None:
                states[server] = STATE_MISSING
            elif sha256_hex(data) != checksum:
                states[server] = STATE_CORRUPTED
            else:
                states[server] = STATE_OK
        return states

    def read_valid(self, owner, file_id, checksum):
        """Return content from the first replica matching the checksum, or None."""
        for server in self.replica_targets:
            data = self._read_bytes(server, owner, file_id)
            if data is not None and sha256_hex(data) == checksum:
                return data
        return None

    def recover(self, owner, file_id, checksum):
        """Rewrite missing or corrupted replicas from a valid copy. Returns recovered servers."""
        good = self.read_valid(owner, file_id, checksum)
        if good is None:
            return []
        states = self.replica_states(owner, file_id, checksum)
        recovered = []
        for server, state in states.items():
            if state in (STATE_MISSING, STATE_CORRUPTED):
                if self._write_bytes(server, owner, file_id, good):
                    recovered.append(server)
        return recovered
