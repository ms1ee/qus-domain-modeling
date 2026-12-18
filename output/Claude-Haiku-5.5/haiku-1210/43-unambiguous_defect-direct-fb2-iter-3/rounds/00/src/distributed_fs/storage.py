"""Storage servers: replicated file storage, health checks and recovery."""
import hashlib
import os
import threading

from distributed_fs.paths import server_path


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    """Manages replicas on the storage server directories.

    Replica layout: servers/<server>/<owner>/<file_id>
    """

    def __init__(self, server_names):
        self.server_names = list(server_names)

    def is_healthy(self, server):
        """A server is healthy when its directory exists and is accessible."""
        path = server_path(server)
        try:
            return os.path.isdir(path) and os.access(
                path, os.R_OK | os.W_OK | os.X_OK
            )
        except OSError:
            return False

    def healthy_servers(self):
        return [s for s in self.server_names if self.is_healthy(s)]

    def replica_path(self, server, owner, file_id):
        return os.path.join(server_path(server), owner, file_id)

    @staticmethod
    def _atomic_write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)

    def write_replicas(self, owner, file_id, data):
        """Synchronously write the data to every healthy server; return written servers."""
        written = []
        for server in self.healthy_servers():
            try:
                self._atomic_write(self.replica_path(server, owner, file_id), data)
                written.append(server)
            except OSError:
                continue
        return written

    def read_bytes(self, server, owner, file_id):
        """Read a replica, or None if unavailable or missing."""
        if not self.is_healthy(server):
            return None
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    def replica_status(self, owner, file_id, expected_sha):
        """Map each server to ok / missing / corrupt / unavailable."""
        result = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                result[server] = "unavailable"
                continue
            data = self.read_bytes(server, owner, file_id)
            if data is None:
                result[server] = "missing"
            elif sha256_hex(data) == expected_sha:
                result[server] = "ok"
            else:
                result[server] = "corrupt"
        return result

    def restore(self, owner, file_id, statuses):
        """Copy a verified replica onto healthy servers that are missing or corrupt."""
        source = None
        for server, status in statuses.items():
            if status == "ok":
                source = self.read_bytes(server, owner, file_id)
                if source is not None:
                    break
        if source is None:
            return []
        restored = []
        for server, status in statuses.items():
            if status in ("missing", "corrupt") and self.is_healthy(server):
                try:
                    self._atomic_write(self.replica_path(server, owner, file_id), source)
                    restored.append(server)
                except OSError:
                    continue
        return restored

    def remove_replicas(self, owner, file_id):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
