"""Storage servers, replicas and the file metadata index."""

import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import METADATA_FILE, server_dir

_INDEX_BUSY = "Metadata store is busy. Please retry later."


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def load_index():
    """Return the metadata index {file_id: entry}."""
    index = read_json(METADATA_FILE, {})
    return index if isinstance(index, dict) else {}


def update_index(mutator, timeout_seconds=30):
    """Apply mutator(index) under the metadata lock and persist the result."""
    with ResourceLock("metadata", timeout_seconds, 5.0, _INDEX_BUSY):
        index = load_index()
        result = mutator(index)
        write_json(METADATA_FILE, index)
    return result


class StorageCluster:
    """Manages the storage server directories and replicas of each file.

    Replica layout: servers/<server>/<owner>/<owner>_<file_name>
    """

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def is_healthy(self, server):
        path = server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {s: ("online" if self.is_healthy(s) else "offline") for s in self.server_names}

    def replica_path(self, server, owner, file_name):
        return os.path.join(server_dir(server), owner, "%s_%s" % (owner, file_name))

    @staticmethod
    def _read(path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    @staticmethod
    def _write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = path + ".tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, file_name, data):
        """Synchronously write data to every healthy server. Returns written servers."""
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                self._write(self.replica_path(server, owner, file_name), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def existing_replicas(self, owner, file_name):
        return [s for s in self.server_names
                if self.is_healthy(s) and os.path.isfile(self.replica_path(s, owner, file_name))]

    def check_replicas(self, owner, file_name, checksum):
        """Return (good_bytes_or_None, {server: state}) where state is
        ok, missing, corrupted or offline."""
        states = {}
        good = None
        for server in self.server_names:
            if not self.is_healthy(server):
                states[server] = "offline"
                continue
            data = self._read(self.replica_path(server, owner, file_name))
            if data is None:
                states[server] = "missing"
            elif checksum is not None and sha256_hex(data) != checksum:
                states[server] = "corrupted"
            else:
                states[server] = "ok"
                if good is None:
                    good = data
        return good, states

    def repair_replicas(self, owner, file_name, good, states):
        """Copy good content onto healthy servers whose replica is missing or corrupted."""
        repaired = []
        for server, state in states.items():
            if state in ("missing", "corrupted"):
                try:
                    self._write(self.replica_path(server, owner, file_name), good)
                    repaired.append(server)
                except OSError:
                    continue
        return repaired

    def delete_replicas(self, owner, file_name):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_name)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
