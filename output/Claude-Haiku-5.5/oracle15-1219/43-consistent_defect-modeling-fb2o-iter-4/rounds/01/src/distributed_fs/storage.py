"""Storage servers with two-way replication, health checks and recovery.

Each file is stored as a replica under servers/<server>/<owner>/<owner>_<name>.
Writes go synchronously to every healthy server. Reads verify checksums and
restore missing or corrupted replicas from an intact copy.
"""

import hashlib
import os

from distributed_fs.config import SERVERS_DIR, STORAGE_SERVER_IDS
from distributed_fs.errors import FSError

STATUS_OK = "OK"
STATUS_MISSING = "MISSING"
STATUS_CORRUPT = "CORRUPT"
STATUS_UNAVAILABLE = "UNAVAILABLE"


def checksum(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def consistency_of(statuses):
    """Classify replica statuses as CONSISTENT, DEGRADED or LOST."""
    values = list(statuses.values())
    if values and all(value == STATUS_OK for value in values):
        return "CONSISTENT"
    if any(value == STATUS_OK for value in values):
        return "DEGRADED"
    return "LOST"


def _atomic_write(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)


def _read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


class StorageServer:
    def __init__(self, server_id):
        self.server_id = server_id
        self.path = os.path.join(SERVERS_DIR, server_id)

    def is_healthy(self):
        """A server is healthy when its directory exists and is writable."""
        return os.path.isdir(self.path) and os.access(self.path, os.W_OK)

    def replica_path(self, owner, file_id):
        return os.path.join(self.path, owner, file_id)


class StorageCluster:
    def __init__(self, server_ids=STORAGE_SERVER_IDS):
        self.servers = [StorageServer(server_id) for server_id in server_ids]
        self._by_id = {server.server_id: server for server in self.servers}

    def health(self):
        return {server.server_id: server.is_healthy() for server in self.servers}

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the data to every healthy server."""
        written = []
        for server in self.servers:
            if not server.is_healthy():
                continue
            try:
                _atomic_write(server.replica_path(owner, file_id), data)
                written.append(server.server_id)
            except OSError:
                continue
        if not written:
            raise FSError("Storage unavailable: no healthy storage server.")
        return written

    def replica_status(self, owner, file_id, expected_checksum):
        """Return server_id -> OK / MISSING / CORRUPT / UNAVAILABLE."""
        statuses = {}
        for server in self.servers:
            sid = server.server_id
            if not server.is_healthy():
                statuses[sid] = STATUS_UNAVAILABLE
                continue
            path = server.replica_path(owner, file_id)
            if not os.path.isfile(path):
                statuses[sid] = STATUS_MISSING
                continue
            try:
                data = _read_bytes(path)
            except OSError:
                statuses[sid] = STATUS_UNAVAILABLE
                continue
            statuses[sid] = STATUS_OK if checksum(data) == expected_checksum else STATUS_CORRUPT
        return statuses

    def read_with_recovery(self, owner, file_id, expected_checksum):
        """Read an intact replica and restore bad replicas. Returns (data, recovered_ids)."""
        statuses = self.replica_status(owner, file_id, expected_checksum)
        donors = [sid for sid, status in statuses.items() if status == STATUS_OK]
        if not donors:
            raise FSError("Data unavailable: no intact replica found.")
        data = _read_bytes(self._by_id[donors[0]].replica_path(owner, file_id))
        recovered = []
        for sid, status in statuses.items():
            server = self._by_id[sid]
            if status in (STATUS_MISSING, STATUS_CORRUPT) and server.is_healthy():
                try:
                    _atomic_write(server.replica_path(owner, file_id), data)
                    recovered.append(sid)
                except OSError:
                    continue
        return data, recovered

    def delete_replicas(self, owner, file_id):
        for server in self.servers:
            if not server.is_healthy():
                continue
            try:
                os.remove(server.replica_path(owner, file_id))
            except OSError:
                pass
