"""Storage servers: replica placement, health checks, verification and recovery."""

import os

from distributed_fs.errors import StorageError
from distributed_fs.fsutils import atomic_write_bytes, sha256_bytes
from distributed_fs.logger import log_event
from distributed_fs.paths import SERVERS_DIR


class StorageCluster:
    def __init__(self, server_names):
        self.servers = list(server_names)

    def server_root(self, server):
        return os.path.join(SERVERS_DIR, server)

    def replica_path(self, server, owner, ident):
        return os.path.join(SERVERS_DIR, server, owner, ident)

    def is_healthy(self, server):
        root = self.server_root(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("ONLINE" if self.is_healthy(s) else "OFFLINE") for s in self.servers}

    def count_files(self, server):
        total = 0
        for _, _, files in os.walk(self.server_root(server)):
            total += sum(1 for f in files if not f.endswith(".tmp"))
        return total

    def write_replicas(self, owner, ident, data):
        """Synchronously write data to every healthy server. Returns servers written."""
        written = []
        for server in self.servers:
            if not self.is_healthy(server):
                continue
            try:
                atomic_write_bytes(self.replica_path(server, owner, ident), data)
                written.append(server)
            except OSError:
                continue
        if not written:
            raise StorageError("No storage server is available.")
        return written

    def delete_replicas(self, owner, ident):
        for server in self.servers:
            path = self.replica_path(server, owner, ident)
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass

    def check_replicas(self, owner, ident, checksum):
        """Return ({server: status}, good_bytes_or_None).

        Status is one of OK, MISSING, CORRUPT, UNAVAILABLE.
        """
        statuses = {}
        good = None
        for server in self.servers:
            if not self.is_healthy(server):
                statuses[server] = "UNAVAILABLE"
                continue
            path = self.replica_path(server, owner, ident)
            if not os.path.isfile(path):
                statuses[server] = "MISSING"
                continue
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                statuses[server] = "UNAVAILABLE"
                continue
            if sha256_bytes(data) == checksum:
                statuses[server] = "OK"
                if good is None:
                    good = data
            else:
                statuses[server] = "CORRUPT"
        return statuses, good

    def repair(self, owner, ident, statuses, good):
        """Rewrite missing or corrupt replicas from a good copy."""
        if good is None:
            return statuses
        for server, status in list(statuses.items()):
            if status in ("MISSING", "CORRUPT") and self.is_healthy(server):
                try:
                    atomic_write_bytes(self.replica_path(server, owner, ident), good)
                    statuses[server] = "RECOVERED"
                    log_event(owner, "RECOVERY", ident, "RECOVERED", f"server={server}")
                except OSError:
                    pass
        return statuses

    @staticmethod
    def replicas_ok(statuses):
        return [s for s, st in statuses.items() if st in ("OK", "RECOVERED")]
