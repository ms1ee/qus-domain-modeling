"""Storage servers: replica placement, health checks and recovery."""
import hashlib
import os

from distributed_fs.errors import DFSError
from distributed_fs.paths import server_dir

STATUS_OK = "OK"
STATUS_MISSING = "MISSING"
STATUS_CORRUPTED = "CORRUPTED"
STATUS_DOWN = "DOWN"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class ReplicaManager:
    """Manages the two replicas of every file under servers/<server>/<owner>/."""

    def __init__(self, servers):
        self.servers = list(servers)

    def server_available(self, server):
        """Health check: the storage directory must exist and be accessible."""
        directory = server_dir(server)
        return os.path.isdir(directory) and os.access(
            directory, os.R_OK | os.W_OK | os.X_OK)

    def replica_path(self, server, owner, file_id):
        return os.path.join(server_dir(server), owner, file_id)

    @staticmethod
    def _read(path):
        with open(path, "rb") as fh:
            return fh.read()

    @staticmethod
    def _write_atomic(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "wb") as fh:
            fh.write(data)
        os.replace(tmp_path, path)

    def replica_status(self, server, owner, file_id, checksum):
        if not self.server_available(server):
            return STATUS_DOWN
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return STATUS_MISSING
        try:
            data = self._read(path)
        except OSError:
            return STATUS_MISSING
        return STATUS_OK if sha256_hex(data) == checksum else STATUS_CORRUPTED

    def statuses(self, owner, file_id, checksum):
        return {s: self.replica_status(s, owner, file_id, checksum)
                for s in self.servers}

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every available storage server."""
        written = []
        for server in self.servers:
            if not self.server_available(server):
                continue
            try:
                self._write_atomic(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def recover(self, owner, file_id, checksum):
        """Restore missing or corrupted replicas from a healthy copy.

        Returns (data, repaired_servers, healthy_servers). data is None when
        no healthy replica exists.
        """
        statuses = self.statuses(owner, file_id, checksum)
        good = [s for s in self.servers if statuses[s] == STATUS_OK]
        data = None
        for server in good:
            try:
                data = self._read(self.replica_path(server, owner, file_id))
                break
            except OSError:
                statuses[server] = STATUS_MISSING
        if data is None:
            return None, [], []
        repaired = []
        for server in self.servers:
            if statuses[server] in (STATUS_MISSING, STATUS_CORRUPTED):
                try:
                    self._write_atomic(self.replica_path(server, owner, file_id), data)
                    repaired.append(server)
                    statuses[server] = STATUS_OK
                except OSError:
                    pass
        healthy = [s for s in self.servers if statuses[s] == STATUS_OK]
        return data, repaired, healthy

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
