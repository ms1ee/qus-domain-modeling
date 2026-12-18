"""Replicated storage on the simulated storage servers and metadata persistence."""

import hashlib
import os

from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.settings import METADATA_FILE, SERVERS_DIR, read_json, write_json

STATUS_OK = "OK"
STATUS_MISSING = "MISSING"
STATUS_CORRUPT = "CORRUPT"
STATUS_OFFLINE = "OFFLINE"
STATUS_REPAIRED = "REPAIRED"


def checksum(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    """Physical storage server directories: servers/<server_id>/<owner>/<file_id>."""

    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    def server_dir(self, server_id):
        return os.path.join(SERVERS_DIR, server_id)

    def replica_path(self, server_id, owner, file_id):
        return os.path.join(self.server_dir(server_id), owner, file_id)

    def is_online(self, server_id):
        path = self.server_dir(server_id)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def read_replica(self, server_id, owner, file_id):
        try:
            with open(self.replica_path(server_id, owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_replica(self, server_id, owner, file_id, data, create_server=False):
        if create_server:
            try:
                os.makedirs(self.server_dir(server_id), exist_ok=True)
            except OSError:
                return False
        elif not self.is_online(server_id):
            return False
        path = self.replica_path(server_id, owner, file_id)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def remove_replica(self, server_id, owner, file_id):
        try:
            os.remove(self.replica_path(server_id, owner, file_id))
        except OSError:
            pass

    def scan(self):
        """Return (server_id, owner, file_id) for every replica physically present."""
        found = []
        for server_id in self.server_ids:
            base = self.server_dir(server_id)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for name in sorted(os.listdir(owner_dir)):
                    if name.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        found.append((server_id, owner, name))
        return found


class ReplicaManager:
    """Keeps every file duplicated on multiple storage servers."""

    def __init__(self, cluster, replica_count=2):
        self.cluster = cluster
        self.replica_count = max(1, int(replica_count))

    def store(self, owner, file_id, data):
        """Synchronously write data to up to replica_count online servers."""
        written = []
        for server_id in self.cluster.server_ids:
            if len(written) >= self.replica_count:
                break
            if self.cluster.write_replica(server_id, owner, file_id, data):
                written.append(server_id)
        if not written:
            raise DFSError("No storage server is available.")
        return written

    def inspect(self, owner, file_id, expected):
        """Return {server_id: (status, data_or_None)} for every configured server."""
        result = {}
        for server_id in self.cluster.server_ids:
            if not self.cluster.is_online(server_id):
                result[server_id] = (STATUS_OFFLINE, None)
                continue
            data = self.cluster.read_replica(server_id, owner, file_id)
            if data is None:
                result[server_id] = (STATUS_MISSING, None)
            elif checksum(data) != expected:
                result[server_id] = (STATUS_CORRUPT, data)
            else:
                result[server_id] = (STATUS_OK, data)
        return result

    def check_and_repair(self, owner, file_id, expected):
        """Detect bad replicas and recover them from a valid copy.

        Returns (report, good_data_or_None, repaired_server_ids).
        report maps server_id to OK / MISSING / CORRUPT / OFFLINE / REPAIRED.
        """
        states = self.inspect(owner, file_id, expected)
        good = None
        for status, data in states.values():
            if status == STATUS_OK:
                good = data
                break
        report = {sid: status for sid, (status, _) in states.items()}
        if good is None:
            return report, None, []
        repaired = []
        for server_id, (status, _) in states.items():
            if status == STATUS_OK:
                continue
            if self.cluster.write_replica(server_id, owner, file_id, good, create_server=True):
                repaired.append(server_id)
                report[server_id] = STATUS_REPAIRED
        return report, good, repaired

    def remove(self, owner, file_id):
        for server_id in self.cluster.server_ids:
            if self.cluster.is_online(server_id):
                self.cluster.remove_replica(server_id, owner, file_id)


class MetadataStore:
    """File metadata persisted in servers/metadata.json."""

    def __init__(self, stale_after=30.0):
        self.stale_after = float(stale_after)

    def _load(self):
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def all(self):
        return self._load()

    def get(self, file_id):
        return self._load().get(file_id)

    def update(self, file_id, record):
        """Set record for file_id, or delete it when record is None."""
        with FileLock("metadata", exclusive=True, wait=5.0, stale_after=self.stale_after):
            data = self._load()
            if record is None:
                data.pop(file_id, None)
            else:
                data[file_id] = record
            write_json(METADATA_FILE, data)
