"""Storage servers: replica placement, health checks, checksums and recovery."""
import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import server_dir

HEALTHY = "healthy"
UNAVAILABLE = "unavailable"


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_text_atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    os.replace(temp_path, path)


class ReplicaManager:
    """Manages the copies of each file on every storage server.

    Replica layout: servers/<server>/<owner>/<owner>_<file_name>
    """

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def health(self, server):
        """Simulated health check: the server directory must be accessible."""
        directory = server_dir(server)
        if os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK):
            return HEALTHY
        return UNAVAILABLE

    def replica_path(self, server, owner, file_id):
        return os.path.join(server_dir(server), owner, file_id)

    def write_all(self, owner, file_id, text):
        """Synchronously write the content to every healthy server."""
        written = []
        failed = []
        for server in self.server_names:
            if self.health(server) != HEALTHY:
                failed.append(server)
                continue
            try:
                _write_text_atomic(self.replica_path(server, owner, file_id), text)
                written.append(server)
            except OSError:
                failed.append(server)
        if not written:
            raise FSError("No storage server is available to store the file.")
        return written, failed

    def delete_all(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def _read_replica(self, server, owner, file_id):
        """Return the replica text, or None when unavailable, missing or unreadable."""
        if self.health(server) != HEALTHY:
            return None
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return None
        try:
            return _read_text(path)
        except (OSError, UnicodeDecodeError):
            return None

    def replica_states(self, owner, file_id, expected_sha):
        """Return a mapping server -> OK / MISSING / CORRUPT / UNAVAILABLE."""
        states = {}
        for server in self.server_names:
            if self.health(server) != HEALTHY:
                states[server] = "UNAVAILABLE"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                states[server] = "MISSING"
                continue
            text = self._read_replica(server, owner, file_id)
            if text is None or sha256_text(text) != expected_sha:
                states[server] = "CORRUPT"
            else:
                states[server] = "OK"
        return states

    def read_valid(self, owner, file_id, expected_sha):
        """Return the content of the first replica matching the checksum."""
        for server in self.server_names:
            text = self._read_replica(server, owner, file_id)
            if text is not None and (expected_sha is None or sha256_text(text) == expected_sha):
                return text
        return None

    def repair(self, owner, file_id, text):
        """Rewrite every healthy replica that does not hold the given content."""
        repaired = []
        for server in self.server_names:
            if self.health(server) != HEALTHY:
                continue
            current = self._read_replica(server, owner, file_id)
            if current == text:
                continue
            try:
                _write_text_atomic(self.replica_path(server, owner, file_id), text)
                repaired.append(server)
            except OSError:
                pass
        return repaired
