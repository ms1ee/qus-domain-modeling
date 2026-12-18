"""Storage servers with two replicas per file, plus file metadata store.

Layout: servers/<server>/<owner>/<owner>_<file_name>
Metadata: servers/metadata.json
"""

import hashlib
import os

from distributed_fs.paths import SERVERS_DIR, METADATA_FILE
from distributed_fs.utils import read_json, write_json_atomic, write_bytes_atomic
from distributed_fs.locks import ResourceLock
from distributed_fs.errors import FSError

HEALTH_ONLINE = "online"
HEALTH_OFFLINE = "offline"


def make_file_id(owner, file_name):
    return f"{owner}_{file_name}"


def checksum_of(data):
    return hashlib.sha256(data).hexdigest()


def _read_bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def ensure_layout(self):
        for server in self.server_names:
            os.makedirs(self.server_dir(server), exist_ok=True)

    def health(self, server):
        directory = self.server_dir(server)
        if os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK):
            return HEALTH_ONLINE
        return HEALTH_OFFLINE

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the data to every available storage server."""
        written = []
        for server in self.server_names:
            if self.health(server) != HEALTH_ONLINE:
                continue
            write_bytes_atomic(self.replica_path(server, owner, file_id), data)
            written.append(server)
        if not written:
            raise FSError("No storage server is available.")
        return written

    def collect(self, owner, file_id, expected_checksum):
        """Check every replica. Returns (statuses, good_bytes_or_None)."""
        statuses = {}
        good = None
        for server in self.server_names:
            if self.health(server) != HEALTH_ONLINE:
                statuses[server] = "offline"
                continue
            data = _read_bytes(self.replica_path(server, owner, file_id))
            if data is None:
                statuses[server] = "missing"
            elif checksum_of(data) != expected_checksum:
                statuses[server] = "corrupted"
            else:
                statuses[server] = "ok"
                if good is None:
                    good = data
        return statuses, good

    def repair(self, owner, file_id, data, statuses):
        """Recover missing or corrupted replicas from a good copy."""
        repaired = []
        for server, status in statuses.items():
            if status in ("missing", "corrupted"):
                write_bytes_atomic(self.replica_path(server, owner, file_id), data)
                statuses[server] = "recovered"
                repaired.append(server)
        return repaired

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def existing_locations(self, owner, file_id):
        return [
            server for server in self.server_names
            if self.health(server) == HEALTH_ONLINE
            and os.path.isfile(self.replica_path(server, owner, file_id))
        ]

    def scan(self):
        """Yield (server, owner, file_id) for every replica on disk."""
        for server in self.server_names:
            base = self.server_dir(server)
            if not os.path.isdir(base):
                continue
            for owner in sorted(os.listdir(base)):
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                for file_id in sorted(os.listdir(owner_dir)):
                    if os.path.isfile(os.path.join(owner_dir, file_id)):
                        yield server, owner, file_id


class MetadataStore:
    def _lock(self):
        return ResourceLock("metadata", wait_seconds=5.0,
                            busy_message="Metadata store is busy. Please retry later.")

    def all(self):
        data = read_json(METADATA_FILE, {"files": {}})
        files = data.get("files", {}) if isinstance(data, dict) else {}
        return files if isinstance(files, dict) else {}

    def get(self, file_id):
        record = self.all().get(file_id)
        return dict(record) if record is not None else None

    def put(self, file_id, record):
        with self._lock():
            files = self.all()
            files[file_id] = record
            write_json_atomic(METADATA_FILE, {"files": files})

    def remove(self, file_id):
        with self._lock():
            files = self.all()
            files.pop(file_id, None)
            write_json_atomic(METADATA_FILE, {"files": files})
