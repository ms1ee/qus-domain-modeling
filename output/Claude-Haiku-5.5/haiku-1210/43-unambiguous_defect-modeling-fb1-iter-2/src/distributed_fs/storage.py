"""Replicated storage across the storage server directories."""

import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import SERVERS_DIR

STATE_OK = "ok"
STATE_REPAIRED = "repaired"
STATE_MISSING = "missing"
STATE_CORRUPTED = "corrupted"
STATE_UNAVAILABLE = "unavailable"
STATE_LOST = "lost"


def checksum(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_path(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_healthy(self, server):
        """A storage server is healthy when its directory exists and is accessible."""
        directory = self.server_path(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def _read(self, server, owner, file_id):
        if not self.is_healthy(server):
            return None
        try:
            with open(self.replica_path(server, owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def _write(self, server, owner, file_id, data):
        path = self.replica_path(server, owner, file_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temp_path = path + ".tmp"
        with open(temp_path, "wb") as handle:
            handle.write(data)
        os.replace(temp_path, path)

    def write_replicas(self, owner, file_id, data):
        """Synchronously write data to every healthy server. Returns the servers written."""
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                self._write(server, owner, file_id, data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("No storage server is available.")
        return written

    def read_verified(self, owner, file_id, expected_checksum):
        """Return the content of the first replica matching the expected checksum, or None."""
        for server in self.server_names:
            data = self._read(server, owner, file_id)
            if data is not None and checksum(data) == expected_checksum:
                return data
        return None

    def inspect(self, owner, file_id, expected_checksum):
        """Return a dict server -> state without modifying anything."""
        states = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                states[server] = STATE_UNAVAILABLE
                continue
            data = self._read(server, owner, file_id)
            if data is None:
                states[server] = STATE_MISSING
            elif checksum(data) == expected_checksum:
                states[server] = STATE_OK
            else:
                states[server] = STATE_CORRUPTED
        return states

    def recover(self, owner, file_id, expected_checksum):
        """Repair missing or corrupted replicas from a good copy. Returns dict server -> state."""
        states = self.inspect(owner, file_id, expected_checksum)
        good = self.read_verified(owner, file_id, expected_checksum)
        if good is None:
            for server, state in list(states.items()):
                if state in (STATE_MISSING, STATE_CORRUPTED):
                    states[server] = STATE_LOST
            return states
        for server, state in list(states.items()):
            if state in (STATE_MISSING, STATE_CORRUPTED):
                try:
                    self._write(server, owner, file_id, good)
                    states[server] = STATE_REPAIRED
                except OSError:
                    states[server] = STATE_LOST
        return states

    def delete_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                os.remove(path)
            except OSError:
                pass

    def health_report(self):
        """Return dict server -> {"healthy": bool, "files": int}."""
        report = {}
        for server in self.server_names:
            healthy = self.is_healthy(server)
            count = 0
            if healthy:
                for _root, _dirs, files in os.walk(self.server_path(server)):
                    count += sum(1 for name in files if not name.endswith(".tmp"))
            report[server] = {"healthy": healthy, "files": count}
        return report
