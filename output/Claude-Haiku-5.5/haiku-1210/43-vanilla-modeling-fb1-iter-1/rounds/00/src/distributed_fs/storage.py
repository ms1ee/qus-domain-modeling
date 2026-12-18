"""Storage server access: replicated file storage with health checks and recovery."""
import hashlib
import os

from distributed_fs.errors import FSError
from distributed_fs.paths import server_root


def sha256_hex(data):
    """Return the SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class StorageManager:
    """Manages replicas of files across storage server directories.

    Replica layout: servers/<server_id>/<owner>/<owner>_<file_name>
    """

    def __init__(self, server_ids):
        self.server_ids = list(server_ids)

    def replica_path(self, server_id, owner, file_id):
        """Return the path of a replica on a storage server."""
        return os.path.join(server_root(server_id), owner, file_id)

    def is_healthy(self, server_id):
        """Check whether a storage server directory is accessible."""
        root = server_root(server_id)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health_report(self):
        """Return health status for every storage server."""
        return {
            server_id: ("healthy" if self.is_healthy(server_id) else "unhealthy")
            for server_id in self.server_ids
        }

    def replica_states(self, owner, file_id):
        """Return present/missing/unavailable per storage server."""
        states = {}
        for server_id in self.server_ids:
            if not os.path.isdir(server_root(server_id)):
                states[server_id] = "unavailable"
            elif os.path.isfile(self.replica_path(server_id, owner, file_id)):
                states[server_id] = "present"
            else:
                states[server_id] = "missing"
        return states

    def present_replicas(self, owner, file_id):
        """Return the servers that currently hold a replica of the file."""
        return [
            server_id
            for server_id, state in self.replica_states(owner, file_id).items()
            if state == "present"
        ]

    @staticmethod
    def _write_bytes(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the file to every storage server.

        Returns (written_server_ids, error_messages). Raises FSError if no
        replica could be written.
        """
        written, errors = [], []
        for server_id in self.server_ids:
            try:
                self._write_bytes(self.replica_path(server_id, owner, file_id), data)
                written.append(server_id)
            except OSError as exc:
                errors.append(f"{server_id}: {exc}")
        if not written:
            raise FSError("Storage unavailable: no replica could be written.")
        return written, errors

    def delete_replicas(self, owner, file_id):
        """Delete all replicas of a file."""
        for server_id in self.server_ids:
            try:
                os.remove(self.replica_path(server_id, owner, file_id))
            except OSError:
                pass

    def verify_and_repair(self, owner, file_id, checksum, repair=True):
        """Verify every replica and optionally recover bad ones.

        Returns (states, good_bytes). States are one of: ok, missing,
        corrupted, unavailable, recovered. good_bytes is None if no intact
        replica exists.
        """
        states = {}
        good = None
        for server_id in self.server_ids:
            if not os.path.isdir(server_root(server_id)):
                states[server_id] = "unavailable"
                continue
            path = self.replica_path(server_id, owner, file_id)
            if not os.path.isfile(path):
                states[server_id] = "missing"
                continue
            try:
                with open(path, "rb") as handle:
                    data = handle.read()
            except OSError:
                states[server_id] = "unavailable"
                continue
            if checksum is not None and sha256_hex(data) != checksum:
                states[server_id] = "corrupted"
                continue
            states[server_id] = "ok"
            if good is None:
                good = data
        if good is None:
            return states, None
        if repair:
            for server_id in self.server_ids:
                if states[server_id] == "ok":
                    continue
                try:
                    self._write_bytes(self.replica_path(server_id, owner, file_id), good)
                    states[server_id] = "recovered"
                except OSError:
                    pass
        return states, good
