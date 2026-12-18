"""Storage servers and two-way replication with checksum verification."""
import hashlib
import os

from distributed_fs import paths
from distributed_fs.errors import DFSError
from distributed_fs.jsonstore import write_bytes_atomic

OK = "OK"
MISSING = "MISSING"
CORRUPT = "CORRUPT"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    @staticmethod
    def _read_bytes(path):
        try:
            with open(path, "rb") as handle:
                return handle.read()
        except OSError:
            return None

    @staticmethod
    def replica_path(server_id, owner, file_id):
        return os.path.join(paths.server_root(server_id), owner, file_id)

    def replica_exists(self, server_id, owner, file_id):
        return os.path.isfile(self.replica_path(server_id, owner, file_id))

    def is_server_healthy(self, server_id):
        root = paths.server_root(server_id)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def server_status(self):
        result = {}
        for server_id in self.server_ids:
            result[server_id] = {
                "status": "ONLINE" if self.is_server_healthy(server_id) else "OFFLINE",
                "path": paths.server_root(server_id),
            }
        return result

    def replica_states(self, file_id, entry):
        expected = entry.get("checksum", "")
        states = {}
        for server_id in entry.get("replicas", []):
            data = self._read_bytes(self.replica_path(server_id, entry["owner"], file_id))
            if data is None:
                states[server_id] = MISSING
            elif sha256_hex(data) != expected:
                states[server_id] = CORRUPT
            else:
                states[server_id] = OK
        return states

    def write_replicas(self, file_id, owner, data):
        """Synchronously write the content to every storage server."""
        for server_id in self.server_ids:
            write_bytes_atomic(self.replica_path(server_id, owner, file_id), data)

    def _copy_to_bad(self, data, file_id, entry, states):
        repaired = []
        for server_id, state in states.items():
            if state != OK:
                write_bytes_atomic(self.replica_path(server_id, entry["owner"], file_id), data)
                repaired.append(server_id)
        return repaired

    def read_verified(self, file_id, entry):
        """Return (content_bytes, repaired_server_ids)."""
        states = self.replica_states(file_id, entry)
        good = [sid for sid in entry.get("replicas", []) if states.get(sid) == OK]
        if not good:
            raise DFSError("No valid replica is available for this file.")
        data = self._read_bytes(self.replica_path(good[0], entry["owner"], file_id))
        if data is None or sha256_hex(data) != entry.get("checksum"):
            raise DFSError("File is being updated by another process. Please retry later.")
        repaired = self._copy_to_bad(data, file_id, entry, states)
        return data, repaired

    def repair(self, file_id, entry):
        """Recover unavailable or corrupted replicas from a healthy copy."""
        states = self.replica_states(file_id, entry)
        good = [sid for sid in entry.get("replicas", []) if states.get(sid) == OK]
        if not good or all(state == OK for state in states.values()):
            return []
        data = self._read_bytes(self.replica_path(good[0], entry["owner"], file_id))
        if data is None or sha256_hex(data) != entry.get("checksum"):
            return []
        return self._copy_to_bad(data, file_id, entry, states)

    def remove_replicas(self, file_id, entry):
        for server_id in entry.get("replicas", []):
            path = self.replica_path(server_id, entry["owner"], file_id)
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                os.rmdir(os.path.dirname(path))
            except OSError:
                pass
