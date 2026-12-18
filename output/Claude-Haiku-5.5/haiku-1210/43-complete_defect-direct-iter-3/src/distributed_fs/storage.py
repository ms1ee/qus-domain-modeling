"""Storage servers with two-way replication, health checks and recovery.

Replica location: servers/<server>/<owner_id>/<file_id>
"""

import hashlib
import os

from distributed_fs import settings
from distributed_fs.errors import FSError

OK = "ok"
MISSING = "missing"
CORRUPT = "corrupt"
UNAVAILABLE = "unavailable"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def server_dir(self, server):
        return os.path.join(settings.SERVERS_DIR, server)

    def replica_path(self, server, owner, file_id):
        return os.path.join(settings.SERVERS_DIR, server, owner, file_id)

    def is_healthy(self, server):
        """A storage node is healthy when its directory exists and is accessible."""
        path = self.server_dir(server)
        return os.path.isdir(path) and os.access(path, os.R_OK | os.W_OK | os.X_OK)

    def health(self):
        return {s: ("online" if self.is_healthy(s) else "offline") for s in self.server_names}

    def restore_server_dirs(self):
        """Recreate missing storage server directories; return the names restored."""
        restored = []
        for server in self.server_names:
            path = self.server_dir(server)
            if not os.path.isdir(path):
                try:
                    os.makedirs(path, exist_ok=True)
                    restored.append(server)
                except OSError:
                    pass
        return restored

    def _write_replica(self, server, owner, file_id, data):
        if not self.is_healthy(server):
            return False
        path = self.replica_path(server, owner, file_id)
        tmp_path = "%s.%d.tmp" % (path, os.getpid())
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(tmp_path, "wb") as handle:
                handle.write(data)
            os.replace(tmp_path, path)
            return True
        except OSError:
            return False

    def store(self, owner, file_id, data):
        """Write the file to every healthy server; return the list written."""
        written = [s for s in self.server_names if self._write_replica(s, owner, file_id, data)]
        if not written:
            raise FSError("No storage server is available.")
        return written

    def _inspect(self, server, owner, file_id, checksum):
        if not self.is_healthy(server):
            return UNAVAILABLE, None
        path = self.replica_path(server, owner, file_id)
        if not os.path.isfile(path):
            return MISSING, None
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return UNAVAILABLE, None
        if sha256_hex(data) != checksum:
            return CORRUPT, None
        return OK, data

    def verify_and_repair(self, owner, file_id, checksum):
        """Check every replica and repair missing/corrupt ones from a good copy.

        Returns a dict:
          before:   server -> status before repair
          repaired: list of servers repaired
          replicas: list of servers holding a valid copy afterwards
          data:     verified content bytes, or None if no valid copy exists
        """
        before = {}
        good = None
        for server in self.server_names:
            status, data = self._inspect(server, owner, file_id, checksum)
            before[server] = status
            if status == OK and good is None:
                good = data
        statuses = dict(before)
        repaired = []
        if good is not None:
            for server, status in before.items():
                if status in (MISSING, CORRUPT) and self._write_replica(server, owner, file_id, good):
                    repaired.append(server)
                    statuses[server] = OK
        replicas = [s for s in self.server_names if statuses[s] == OK]
        return {"before": before, "repaired": repaired, "replicas": replicas, "data": good}

    def distribution(self, owner, file_id):
        """Return server -> True/False indicating whether a replica is present."""
        return {
            s: os.path.isfile(self.replica_path(s, owner, file_id))
            for s in self.server_names
        }

    def delete(self, owner, file_id):
        for server in self.server_names:
            try:
                os.remove(self.replica_path(server, owner, file_id))
            except OSError:
                pass
