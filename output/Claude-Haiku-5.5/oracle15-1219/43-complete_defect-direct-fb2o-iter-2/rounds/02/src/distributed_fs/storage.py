"""Storage servers: replicated file storage with health checks, checksums and recovery.

Each storage server is a directory servers/<server>/. A file replica is stored at
servers/<server>/<owner>/<owner>_<name>. A server is healthy when its directory is
accessible; otherwise it is reported as unavailable.
"""
import hashlib
import os
import uuid

from distributed_fs.errors import DFSError
from distributed_fs.paths import SERVERS_DIR

OK = "OK"
MISSING = "MISSING"
CORRUPT = "CORRUPT"
UNAVAILABLE = "UNAVAILABLE"
REPAIRED = "REPAIRED"


def checksum(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_names, replica_count=2):
        self.server_names = list(server_names)
        self.replica_count = max(1, int(replica_count))

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, identifier):
        return os.path.join(self.server_dir(server), owner, identifier)

    def is_healthy(self, server):
        """Health monitoring: the server directory must exist and be accessible."""
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health_report(self):
        return {s: ("available" if self.is_healthy(s) else "unavailable") for s in self.server_names}

    def _write_bytes(self, path, data):
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, identifier, data):
        """Synchronously write the data to up to replica_count healthy servers."""
        written = []
        for server in self.server_names:
            if len(written) >= self.replica_count:
                break
            if not self.is_healthy(server):
                continue
            try:
                self._write_bytes(self.replica_path(server, owner, identifier), data)
            except OSError:
                continue
            written.append(server)
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def remove_replicas(self, owner, identifier):
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            path = self.replica_path(server, owner, identifier)
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def inspect(self, owner, identifier, expected_checksum):
        """Check every server. Returns (valid_data_or_None, {server: status})."""
        statuses = {}
        good = None
        for server in self.server_names:
            if not self.is_healthy(server):
                statuses[server] = UNAVAILABLE
                continue
            path = self.replica_path(server, owner, identifier)
            if not os.path.isfile(path):
                statuses[server] = MISSING
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                statuses[server] = MISSING
                continue
            if checksum(data) == expected_checksum:
                statuses[server] = OK
                if good is None:
                    good = data
            else:
                statuses[server] = CORRUPT
        return good, statuses

    def repair(self, owner, identifier, good, statuses):
        """Recreate missing or corrupt replicas from a valid copy. Returns repaired servers."""
        repaired = []
        for server, status in statuses.items():
            if status not in (MISSING, CORRUPT):
                continue
            try:
                self._write_bytes(self.replica_path(server, owner, identifier), good)
            except OSError:
                continue
            statuses[server] = REPAIRED
            repaired.append(server)
        return repaired
