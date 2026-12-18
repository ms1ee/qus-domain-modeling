"""Storage servers (replicas) and file metadata (servers/metadata.json)."""
import os

from distributed_fs.common import (
    DEFAULT_OPERATION_TIMEOUT,
    LOCK_WAIT_SECONDS,
    FSError,
    atomic_write_bytes,
    read_json,
    sha256_hex,
    write_json,
)
from distributed_fs.locks import locked
from distributed_fs.paths import METADATA_FILE, SERVERS_DIR

REPLICA_OK = "OK"
REPLICA_MISSING = "MISSING"
REPLICA_CORRUPTED = "CORRUPTED"
REPLICA_UNAVAILABLE = "UNAVAILABLE"
REPLICA_RECOVERED = "RECOVERED"


class StorageCluster:
    """Manages replicas of each file across the storage server directories."""

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def is_healthy(self, server):
        """Health check: the storage directory exists and is accessible."""
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK | os.X_OK)

    def replica_path(self, server, owner, file_name):
        return os.path.join(self.server_dir(server), owner, f"{owner}_{file_name}")

    def write_replicas(self, owner, file_name, data):
        """Synchronously write the file to every healthy storage server. Returns written servers."""
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                atomic_write_bytes(self.replica_path(server, owner, file_name), data)
            except OSError:
                continue
            written.append(server)
        return written

    def check(self, owner, file_name, checksum, repair=True):
        """Verify every replica against the checksum.

        Returns (intact_data_or_None, {server: state}, [repaired_servers]).
        When repair is True, missing or corrupted replicas are rebuilt from an
        intact copy on servers that are available.
        """
        states = {}
        good = None
        for server in self.server_names:
            if not self.is_healthy(server):
                states[server] = REPLICA_UNAVAILABLE
                continue
            path = self.replica_path(server, owner, file_name)
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except FileNotFoundError:
                states[server] = REPLICA_MISSING
                continue
            except OSError:
                states[server] = REPLICA_CORRUPTED
                continue
            if sha256_hex(data) == checksum:
                states[server] = REPLICA_OK
                if good is None:
                    good = data
            else:
                states[server] = REPLICA_CORRUPTED

        repaired = []
        if good is not None and repair:
            for server, state in list(states.items()):
                if state in (REPLICA_MISSING, REPLICA_CORRUPTED):
                    try:
                        atomic_write_bytes(self.replica_path(server, owner, file_name), good)
                    except OSError:
                        continue
                    states[server] = REPLICA_RECOVERED
                    repaired.append(server)
        return good, states, repaired

    def remove_replicas(self, owner, file_name):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_name)
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass


class MetadataStore:
    """File metadata keyed by file identifier '{owner}_{name}'."""

    def __init__(self, timeout=DEFAULT_OPERATION_TIMEOUT):
        self.timeout = timeout

    def all(self):
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        return self.all().get(file_id)

    def put(self, file_id, entry):
        with locked("metadata", "Metadata store is busy, please retry later.",
                    LOCK_WAIT_SECONDS, self.timeout):
            data = self.all()
            data[file_id] = entry
            write_json(METADATA_FILE, data)

    def remove(self, file_id):
        with locked("metadata", "Metadata store is busy, please retry later.",
                    LOCK_WAIT_SECONDS, self.timeout):
            data = self.all()
            data.pop(file_id, None)
            write_json(METADATA_FILE, data)
