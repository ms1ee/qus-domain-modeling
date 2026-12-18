"""Storage servers: replica placement, health checks and integrity checks."""
import hashlib
import os

from .constants import SERVER_NAMES, SERVERS_DIR


def checksum(content):
    """SHA-256 hex digest of the UTF-8 encoded content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class StorageCluster:
    """Manages the storage server directories servers/<server>/<owner>/<file_id>."""

    def __init__(self, server_names=SERVER_NAMES):
        self.server_names = list(server_names)

    def server_dir(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(SERVERS_DIR, server, owner, file_id)

    def is_healthy(self, server):
        """A storage node is healthy when its directory is accessible."""
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health_report(self):
        return {s: ("healthy" if self.is_healthy(s) else "unavailable") for s in self.server_names}

    @staticmethod
    def _read_text(path):
        try:
            with open(path, "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def inspect(self, owner, file_id, replicas, expected_checksum):
        """Check every replica. Returns (statuses, good_content).

        Status values: OK, MISSING, CORRUPT, UNAVAILABLE.
        good_content is the content of the first OK replica, or None.
        """
        statuses = {}
        good = None
        for server in replicas:
            if not self.is_healthy(server):
                statuses[server] = "UNAVAILABLE"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                statuses[server] = "MISSING"
                continue
            content = self._read_text(path)
            if content is None or checksum(content) != expected_checksum:
                statuses[server] = "CORRUPT"
                continue
            statuses[server] = "OK"
            if good is None:
                good = content
        return statuses, good

    def write_replica(self, server, owner, file_id, content):
        """Write one replica atomically. Returns True on success."""
        if not self.is_healthy(server):
            return False
        path = self.replica_path(server, owner, file_id)
        tmp_path = path + ".tmp"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def write_all(self, owner, file_id, content):
        """Synchronously write all replicas. Returns the list of servers written."""
        written = []
        for server in self.server_names:
            if self.write_replica(server, owner, file_id, content):
                written.append(server)
        return written

    def delete_replica(self, server, owner, file_id):
        if not self.is_healthy(server):
            return
        try:
            os.remove(self.replica_path(server, owner, file_id))
        except OSError:
            pass
