"""Storage servers: replica placement, health checks, verification and recovery."""
import os

from distributed_fs import paths
from distributed_fs.errors import StorageError
from distributed_fs.fileutil import atomic_write_text, read_text, sha256_text


def make_file_id(owner, name):
    """File identifier in the ``{owner_id}_{file_name}`` format."""
    return f"{owner}_{name}"


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_dir(self, server):
        return os.path.join(paths.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(self.server_dir(server), owner, file_id)

    def is_healthy(self, server):
        directory = self.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("ONLINE" if self.is_healthy(s) else "OFFLINE") for s in self.server_names}

    def write_replicas(self, file_id, owner, content):
        """Synchronously write to every healthy server. Returns the servers written."""
        written = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            try:
                atomic_write_text(self.replica_path(server, owner, file_id), content)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def inspect(self, file_id, owner, checksum):
        """Return (statuses, contents). Status: OK, MISSING, CORRUPT or UNAVAILABLE."""
        statuses = {}
        contents = {}
        for server in self.server_names:
            if not self.is_healthy(server):
                statuses[server] = "UNAVAILABLE"
                continue
            path = self.replica_path(server, owner, file_id)
            if not os.path.isfile(path):
                statuses[server] = "MISSING"
                continue
            try:
                text = read_text(path)
            except (OSError, UnicodeDecodeError):
                statuses[server] = "CORRUPT"
                continue
            if sha256_text(text) != checksum:
                statuses[server] = "CORRUPT"
                continue
            statuses[server] = "OK"
            contents[server] = text
        return statuses, contents

    def recover(self, file_id, owner, content, statuses):
        """Rewrite missing or corrupt replicas from a known good copy."""
        repaired = []
        for server, status in statuses.items():
            if status in ("MISSING", "CORRUPT") and self.is_healthy(server):
                try:
                    atomic_write_text(self.replica_path(server, owner, file_id), content)
                    repaired.append(server)
                except OSError:
                    continue
        return repaired

    def delete_replicas(self, file_id, owner):
        for server in self.server_names:
            path = self.replica_path(server, owner, file_id)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                continue

    def scan(self):
        """Return (server, owner, file_id) for every replica on a healthy server."""
        results = []
        for server in self.server_names:
            if not self.is_healthy(server):
                continue
            base = self.server_dir(server)
            try:
                owners = sorted(os.listdir(base))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(base, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    names = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for name in names:
                    if name.startswith(".") or name.endswith(".tmp"):
                        continue
                    if os.path.isfile(os.path.join(owner_dir, name)):
                        results.append((server, owner, name))
        return results

    def distribution(self):
        counts = {server: 0 for server in self.server_names}
        for server, _owner, _name in self.scan():
            counts[server] += 1
        return counts
