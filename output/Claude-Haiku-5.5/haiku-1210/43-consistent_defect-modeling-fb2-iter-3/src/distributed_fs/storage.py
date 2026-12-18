"""Storage servers, replica management and the file index.

Each file is replicated to every healthy storage server directory at
servers/<server_id>/<owner>/<owner>_<file_name>.
"""
import os
from collections import Counter

from distributed_fs import paths
from distributed_fs.errors import FSError
from distributed_fs.fileutil import atomic_write_bytes, read_json, write_json
from distributed_fs.protocol import STATUS_UNAVAILABLE


class FileIndex:
    """Metadata index stored in servers/file_index.json."""

    def __init__(self, path=paths.FILE_INDEX_FILE):
        self.path = path

    @staticmethod
    def key(owner, file_name):
        return f"{owner}_{file_name}"

    def load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def save(self, data):
        write_json(self.path, data)


class StorageCluster:
    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    def server_root(self, server_id):
        return os.path.join(paths.SERVERS_DIR, server_id)

    def is_healthy(self, server_id):
        root = self.server_root(server_id)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        return {sid: self.is_healthy(sid) for sid in self.server_ids}

    def replica_path(self, server_id, owner, file_name):
        return os.path.join(self.server_root(server_id), owner, f"{owner}_{file_name}")

    def replica_state(self, server_id, owner, file_name):
        if not self.is_healthy(server_id):
            return "unavailable"
        if not os.path.isfile(self.replica_path(server_id, owner, file_name)):
            return "missing"
        return "ok"

    def replica_states(self, owner, file_name):
        return {sid: self.replica_state(sid, owner, file_name) for sid in self.server_ids}

    def _read_replica(self, server_id, owner, file_name):
        if self.replica_state(server_id, owner, file_name) != "ok":
            return None
        try:
            with open(self.replica_path(server_id, owner, file_name), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_replicas(self, owner, file_name, data):
        """Synchronously write the content to every healthy server; return written server ids."""
        written = []
        for sid in self.server_ids:
            if not self.is_healthy(sid):
                continue
            try:
                atomic_write_bytes(self.replica_path(sid, owner, file_name), data)
            except OSError:
                continue
            written.append(sid)
        if not written:
            raise FSError("No healthy storage server is available.", STATUS_UNAVAILABLE)
        return written

    def read_content(self, owner, file_name):
        for sid in self.server_ids:
            data = self._read_replica(sid, owner, file_name)
            if data is not None:
                return data
        raise FSError("No available replica for this file.", STATUS_UNAVAILABLE)

    def check_replicas(self, owner, file_name, expected_size=None):
        """Return a mapping server_id -> ok | missing | unavailable | unreadable | mismatch."""
        states = {}
        contents = {}
        for sid in self.server_ids:
            data = self._read_replica(sid, owner, file_name)
            if data is None:
                state = self.replica_state(sid, owner, file_name)
                states[sid] = "unreadable" if state == "ok" else state
            else:
                contents[sid] = data
        if contents:
            candidates = [sid for sid, data in contents.items()
                          if expected_size is None or len(data) == expected_size]
            if not candidates:
                candidates = list(contents)
            counts = Counter(contents[sid] for sid in candidates)
            reference = counts.most_common(1)[0][0]
            for sid, data in contents.items():
                states[sid] = "ok" if data == reference else "mismatch"
            if expected_size is not None and len(reference) != expected_size:
                for sid in contents:
                    states[sid] = "mismatch"
        return states

    def recover(self, owner, file_name, expected_size=None):
        """Restore missing or inconsistent replicas from an intact copy."""
        states = self.check_replicas(owner, file_name, expected_size)
        bad = [sid for sid, st in states.items() if st != "ok"]
        if not bad:
            return []
        good = [sid for sid, st in states.items() if st == "ok"]
        if not good:
            raise FSError("No intact replica available for recovery.", STATUS_UNAVAILABLE)
        data = self._read_replica(good[0], owner, file_name)
        if data is None:
            raise FSError("No intact replica available for recovery.", STATUS_UNAVAILABLE)
        recovered = []
        for sid in bad:
            if not self.is_healthy(sid):
                continue
            try:
                atomic_write_bytes(self.replica_path(sid, owner, file_name), data)
            except OSError:
                continue
            recovered.append(sid)
        return recovered

    def delete_replicas(self, owner, file_name):
        for sid in self.server_ids:
            path = self.replica_path(sid, owner, file_name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass
            owner_dir = os.path.join(self.server_root(sid), owner)
            try:
                os.rmdir(owner_dir)
            except OSError:
                pass
