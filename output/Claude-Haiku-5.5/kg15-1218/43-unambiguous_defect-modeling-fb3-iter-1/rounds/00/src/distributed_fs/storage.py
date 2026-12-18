"""Storage server access: replica files under servers/server{id}/{owner}/."""
import os

from distributed_fs import paths
from distributed_fs.fileutil import read_text, write_text_atomic


class StorageManager:
    def __init__(self, server_names):
        self.server_names = list(server_names)
        for name in self.server_names:
            os.makedirs(paths.server_dir(name), exist_ok=True)

    def is_available(self, server):
        """Health check: the server directory exists and is accessible."""
        directory = paths.server_dir(server)
        return os.path.isdir(directory) and os.access(directory, os.R_OK | os.W_OK)

    def try_restore(self, server):
        """Recreate a missing server directory. Returns availability afterwards."""
        if not self.is_available(server):
            try:
                os.makedirs(paths.server_dir(server), exist_ok=True)
            except OSError:
                return False
        return self.is_available(server)

    def health_report(self):
        return {name: ("healthy" if self.is_available(name) else "unavailable")
                for name in self.server_names}

    @staticmethod
    def replica_path(server, owner, file_id):
        return os.path.join(paths.server_dir(server), owner, file_id)

    def replica_exists(self, server, owner, file_id):
        return self.is_available(server) and os.path.isfile(
            self.replica_path(server, owner, file_id))

    def read_replica(self, server, owner, file_id):
        """Return replica content, or None if missing or unavailable."""
        if not self.is_available(server):
            return None
        return read_text(self.replica_path(server, owner, file_id))

    def write_replica(self, server, owner, file_id, content):
        if not self.is_available(server):
            return False
        try:
            write_text_atomic(self.replica_path(server, owner, file_id), content)
            return True
        except OSError:
            return False

    def remove_replica(self, server, owner, file_id):
        try:
            os.remove(self.replica_path(server, owner, file_id))
        except OSError:
            pass
