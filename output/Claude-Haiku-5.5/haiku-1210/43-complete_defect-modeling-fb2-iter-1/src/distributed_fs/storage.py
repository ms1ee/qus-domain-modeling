"""Storage servers (replica directories) and the file metadata index."""

import os

from distributed_fs.common import (METADATA_FILE, SERVERS_DIR, current_client_id,
                                   read_json, sha256_bytes, write_json_atomic)
from distributed_fs.filelock import FileLock


class StorageCluster:
    """Fixed set of storage server directories: servers/<server>/<owner>/<file_id>."""

    def __init__(self, server_names):
        self.server_names = list(server_names)
        for name in self.server_names:
            os.makedirs(self.server_path(name), exist_ok=True)

    def server_path(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_path(server), owner, file_id)

    def is_healthy(self, server):
        """Health monitoring: a server is healthy when its directory is accessible."""
        path = self.server_path(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {s: ("healthy" if self.is_healthy(s) else "unavailable")
                for s in self.server_names}

    def inspect(self, server, owner, file_id, checksum):
        """Return (state, data). state is unavailable, missing, corrupt or ok."""
        if not self.is_healthy(server):
            return "unavailable", None
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return "missing", None
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            return "missing", None
        if sha256_bytes(data) != checksum:
            return "corrupt", data
        return "ok", data

    def replica_state(self, server, owner, file_id):
        """Existence state of a replica without content verification."""
        if not self.is_healthy(server):
            return "unavailable"
        return "present" if os.path.isfile(self.replica_path(server, owner, file_id)) else "missing"

    def write_bytes(self, server, owner, file_id, data):
        """Write one replica atomically. Returns False if the server is unavailable."""
        if not self.is_healthy(server):
            return False
        path = self.replica_path(server, owner, file_id)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp_path = path + ".tmp"
            with open(tmp_path, "wb") as fh:
                fh.write(data)
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def write_all(self, owner, file_id, data):
        """Synchronously write both replicas. Returns the list of servers written."""
        return [s for s in self.server_names if self.write_bytes(s, owner, file_id, data)]

    def delete_all(self, owner, file_id):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def count_files(self, server):
        base = self.server_path(server)
        if not os.path.isdir(base):
            return 0
        count = 0
        try:
            for owner in os.listdir(base):
                owner_dir = os.path.join(base, owner)
                if os.path.isdir(owner_dir):
                    count += sum(1 for f in os.listdir(owner_dir) if not f.endswith(".tmp"))
        except OSError:
            return count
        return count


class MetadataStore:
    """File metadata index stored in servers/metadata.json."""

    @staticmethod
    def _lock():
        return FileLock("metadata", owner=current_client_id())

    @staticmethod
    def _load():
        data = read_json(METADATA_FILE, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        with self._lock():
            record = self._load().get(file_id)
            return dict(record) if record else None

    def put(self, file_id, record):
        with self._lock():
            data = self._load()
            data[file_id] = dict(record)
            write_json_atomic(METADATA_FILE, data)

    def remove(self, file_id):
        with self._lock():
            data = self._load()
            if file_id in data:
                del data[file_id]
                write_json_atomic(METADATA_FILE, data)

    def all(self):
        with self._lock():
            return {k: dict(v) for k, v in self._load().items()}
