"""Storage server directories and replica file access."""

import os

from distributed_fs.paths import server_directory


class StorageServer:
    """A storage server backed by servers/<server_id>/."""

    def __init__(self, server_id):
        self.server_id = server_id
        self.directory_path = server_directory(server_id)

    def is_available(self):
        """Health check: the server directory exists and is accessible."""
        return (os.path.isdir(self.directory_path)
                and os.access(self.directory_path, os.R_OK | os.W_OK))

    def health_status(self):
        return "ONLINE" if self.is_available() else "OFFLINE"

    def restore_directory(self):
        """Recreate the server directory if it is unavailable. Returns True if restored."""
        if self.is_available():
            return False
        try:
            os.makedirs(self.directory_path, exist_ok=True)
        except OSError:
            return False
        return self.is_available()

    def replica_path(self, owner_id, file_id):
        return os.path.join(self.directory_path, owner_id, file_id)

    def has_replica(self, owner_id, file_id):
        return self.is_available() and os.path.isfile(self.replica_path(owner_id, file_id))

    def read_replica(self, owner_id, file_id):
        with open(self.replica_path(owner_id, file_id), "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def write_replica(self, owner_id, file_id, content):
        path = self.replica_path(owner_id, file_id)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    def delete_replica(self, owner_id, file_id):
        path = self.replica_path(owner_id, file_id)
        if os.path.isfile(path):
            os.remove(path)
