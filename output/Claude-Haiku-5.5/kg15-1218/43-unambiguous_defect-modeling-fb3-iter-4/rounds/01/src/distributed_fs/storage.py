"""Replicated file storage on the storage servers (servers/server1, servers/server2).

Each file is stored as a replica on every healthy storage server under
servers/<server>/<owner>/<owner>_<name>. A server is healthy when its directory
exists and is accessible.
"""
import hashlib
import os

from distributed_fs.paths import SERVER_NAMES, SERVERS_DIR

TEMP_SUFFIX = ".tmp"


def sha256_bytes(data):
    """Return the SHA-256 hex digest of data."""
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}{TEMP_SUFFIX}"
    with open(tmp_path, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)


class StorageManager:
    """Manages replicas across storage servers."""

    def __init__(self, server_names=None):
        self.server_names = list(server_names) if server_names else list(SERVER_NAMES)

    def server_path(self, name):
        return os.path.join(SERVERS_DIR, name)

    def replica_path(self, name, owner, file_id):
        return os.path.join(SERVERS_DIR, name, owner, file_id)

    def is_healthy(self, name):
        """Health check by directory accessibility."""
        path = self.server_path(name)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK)

    def health_report(self):
        return {name: ("online" if self.is_healthy(name) else "offline") for name in self.server_names}

    @staticmethod
    def _read(path):
        with open(path, "rb") as handle:
            return handle.read()

    def replica_state(self, name, owner, file_id, checksum):
        """Return one of: ok, missing, corrupt, unavailable."""
        if not self.is_healthy(name):
            return "unavailable"
        path = self.replica_path(name, owner, file_id)
        if not os.path.isfile(path):
            return "missing"
        try:
            data = self._read(path)
        except OSError:
            return "missing"
        return "ok" if sha256_bytes(data) == checksum else "corrupt"

    def replica_states(self, owner, file_id, checksum):
        return {name: self.replica_state(name, owner, file_id, checksum) for name in self.server_names}

    def present_servers(self, owner, file_id):
        """Servers that are healthy and currently hold a replica of the file."""
        return [name for name in self.server_names
                if self.is_healthy(name) and os.path.isfile(self.replica_path(name, owner, file_id))]

    def write_replicas(self, owner, file_id, data):
        """Write data to every healthy server. Returns the list of servers written."""
        written = []
        for name in self.server_names:
            if not self.is_healthy(name):
                continue
            try:
                _atomic_write(self.replica_path(name, owner, file_id), data)
                written.append(name)
            except OSError:
                continue
        return written

    def read_verified(self, owner, file_id, checksum):
        """Return bytes from the first replica whose checksum matches, or None."""
        for name in self.server_names:
            if self.replica_state(name, owner, file_id, checksum) == "ok":
                try:
                    return self._read(self.replica_path(name, owner, file_id))
                except OSError:
                    continue
        return None

    def delete_replicas(self, owner, file_id):
        removed = []
        for name in self.server_names:
            if not self.is_healthy(name):
                continue
            path = self.replica_path(name, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                    removed.append(name)
                except OSError:
                    pass
        return removed

    def heal_file(self, owner, file_id, checksum):
        """Recover missing or corrupt replicas on healthy servers from a verified copy.

        Returns the list of repaired servers, or None when no verified copy exists.
        """
        good = self.read_verified(owner, file_id, checksum)
        if good is None:
            return None
        repaired = []
        for name in self.server_names:
            if self.replica_state(name, owner, file_id, checksum) in ("missing", "corrupt"):
                try:
                    _atomic_write(self.replica_path(name, owner, file_id), good)
                    repaired.append(name)
                except OSError:
                    pass
        return repaired
