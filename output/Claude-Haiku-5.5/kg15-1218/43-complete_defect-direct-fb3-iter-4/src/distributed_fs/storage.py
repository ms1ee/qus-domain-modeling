"""Storage servers: directories servers/<server>/<owner>/<owner>_<name>."""
import os

from distributed_fs.jsonio import write_bytes_atomic
from distributed_fs.paths import server_dir


class StorageCluster:
    def __init__(self, server_names):
        self.server_names = list(server_names)

    def is_available(self, server):
        """A storage server is healthy when its root directory is accessible."""
        root = server_dir(server)
        return os.path.isdir(root) and os.access(root, os.R_OK | os.W_OK)

    def health(self):
        return {s: ("ONLINE" if self.is_available(s) else "OFFLINE") for s in self.server_names}

    @staticmethod
    def replica_path(server, owner, file_id):
        return os.path.join(server_dir(server), owner, file_id)

    def replica_present(self, server, owner, file_id):
        return self.is_available(server) and os.path.isfile(self.replica_path(server, owner, file_id))

    def read_replica(self, server, owner, file_id):
        if not self.is_available(server):
            return None
        try:
            with open(self.replica_path(server, owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write_replica(self, server, owner, file_id, data):
        if not self.is_available(server):
            return False
        try:
            write_bytes_atomic(self.replica_path(server, owner, file_id), data)
            return True
        except OSError:
            return False

    def remove_replica(self, server, owner, file_id):
        try:
            os.remove(self.replica_path(server, owner, file_id))
        except OSError:
            pass

    def scan(self):
        """Yield (server, owner, file_id) for every replica on available servers."""
        for server in self.server_names:
            if not self.is_available(server):
                continue
            root = server_dir(server)
            try:
                owners = sorted(os.listdir(root))
            except OSError:
                continue
            for owner in owners:
                owner_dir = os.path.join(root, owner)
                if not os.path.isdir(owner_dir):
                    continue
                try:
                    entries = sorted(os.listdir(owner_dir))
                except OSError:
                    continue
                for file_id in entries:
                    path = os.path.join(owner_dir, file_id)
                    if file_id.endswith(".tmp") or not os.path.isfile(path):
                        continue
                    yield server, owner, file_id
