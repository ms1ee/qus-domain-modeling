"""Storage server access, replication, health checks and recovery.

Every file is stored on each available storage server in
servers/<server>/<owner>/<owner>_<file_name>.
"""
import hashlib
import os

from distributed_fs import paths
from distributed_fs.errors import FSError


def checksum(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _write_atomic(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write(content)
    os.replace(tmp, path)


class StorageManager:
    def __init__(self, servers):
        self.servers = list(servers)

    def is_available(self, server):
        """Health check: the server directory must exist and be accessible."""
        root = paths.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def available_servers(self):
        return [server for server in self.servers if self.is_available(server)]

    def replica_path(self, server, owner, file_id):
        return os.path.join(paths.server_root(server), owner, file_id)

    def write_replicas(self, owner, file_id, content):
        """Synchronously write the content to every available server."""
        targets = self.available_servers()
        if not targets:
            raise FSError("No storage server is available.")
        written = []
        for server in targets:
            try:
                _write_atomic(self.replica_path(server, owner, file_id), content)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise FSError("Failed to write file to any storage server.")
        return written

    def inspect(self, owner, file_id, expected_checksum):
        """Return (statuses, good_content). good_content is None if no valid copy exists."""
        statuses = {}
        good = None
        for server in self.servers:
            if not self.is_available(server):
                statuses[server] = "unavailable"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                statuses[server] = "missing"
                continue
            try:
                with open(path, "r", encoding="utf-8", newline="") as handle:
                    content = handle.read()
            except (OSError, UnicodeDecodeError):
                statuses[server] = "corrupt"
                continue
            if checksum(content) != expected_checksum:
                statuses[server] = "corrupt"
                continue
            statuses[server] = "ok"
            if good is None:
                good = content
        return statuses, good

    def repair(self, owner, file_id, statuses, good_content):
        """Recreate missing or corrupt replicas from a valid copy. Returns repaired servers."""
        repaired = []
        if good_content is None:
            return repaired
        for server, state in statuses.items():
            if state in ("missing", "corrupt"):
                try:
                    _write_atomic(self.replica_path(server, owner, file_id), good_content)
                    repaired.append(server)
                except OSError:
                    continue
        return repaired

    def presence(self, owner, file_id):
        result = {}
        for server in self.servers:
            if not self.is_available(server):
                result[server] = "unavailable"
            elif os.path.isfile(self.replica_path(server, owner, file_id)):
                result[server] = "present"
            else:
                result[server] = "missing"
        return result

    def remove_replicas(self, owner, file_id):
        for server in self.servers:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass
