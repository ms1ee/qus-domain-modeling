"""Storage servers: replica placement, health monitoring and recovery."""

import hashlib
import os
import tempfile

from distributed_fs.config import SERVERS_DIR
from distributed_fs.errors import StorageError


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def _read_bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


class StorageCluster:
    """Manages replicas in servers/<server>/<owner>/<file_id>."""

    def __init__(self, server_names, replica_count=2):
        self.server_names = [str(s) for s in server_names]
        self.replica_count = max(1, int(replica_count))

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_online(self, server):
        """Health check: the server directory must exist and be accessible."""
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health(self):
        return {server: self.is_online(server) for server in self.server_names}

    def ensure_server_dirs(self):
        for server in self.server_names:
            os.makedirs(self.server_dir(server), exist_ok=True)

    def write(self, owner, file_id, data):
        """Write the content to up to replica_count online servers."""
        online = [s for s in self.server_names if self.is_online(s)]
        if not online:
            raise StorageError("No storage server is available.")
        written = []
        for server in online[: self.replica_count]:
            try:
                _atomic_write(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise StorageError("Failed to write any replica.")
        return written

    def read(self, owner, file_id, expected_sha):
        """Return the content of the first replica matching the expected hash."""
        for server in self.server_names:
            if not self.is_online(server):
                continue
            data = _read_bytes(self.replica_path(server, owner, file_id))
            if data is None:
                continue
            if expected_sha is None or sha256_bytes(data) == expected_sha:
                return data
        raise StorageError("No valid replica is available.")

    def replica_states(self, owner, file_id, expected_sha):
        """Return server -> ok | missing | corrupt | offline."""
        states = {}
        for server in self.server_names:
            if not self.is_online(server):
                states[server] = "offline"
                continue
            data = _read_bytes(self.replica_path(server, owner, file_id))
            if data is None:
                states[server] = "missing"
            elif expected_sha is None or sha256_bytes(data) == expected_sha:
                states[server] = "ok"
            else:
                states[server] = "corrupt"
        return states

    def remove(self, owner, file_id):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass

    def recover(self, owner, file_id, expected_sha):
        """Rebuild unhealthy replicas from a valid copy. Returns repaired servers."""
        states = self.replica_states(owner, file_id, expected_sha)
        if all(state == "ok" for state in states.values()):
            return []
        good = None
        for server in self.server_names:
            if states[server] == "ok":
                good = _read_bytes(self.replica_path(server, owner, file_id))
                if good is not None:
                    break
        if good is None:
            raise StorageError(f"Unrecoverable: no valid replica of {file_id}.")
        repaired = []
        for server in self.server_names:
            if states[server] == "ok":
                continue
            try:
                os.makedirs(self.server_dir(server), exist_ok=True)
                _atomic_write(self.replica_path(server, owner, file_id), good)
                repaired.append(server)
            except OSError:
                continue
        return repaired
