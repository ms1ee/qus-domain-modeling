"""Storage servers: replica files under servers/<server>/<owner>/<file_id>."""

import os

from distributed_fs import layout


class StorageServer:
    def __init__(self, server_id, directory):
        self.server_id = server_id
        self.directory = directory

    def is_healthy(self):
        return os.path.isdir(self.directory) and os.access(self.directory, os.W_OK)

    def replica_path(self, owner, file_id):
        return os.path.join(self.directory, owner, file_id)

    def exists(self, owner, file_id):
        return self.is_healthy() and os.path.isfile(self.replica_path(owner, file_id))

    def read_bytes(self, owner, file_id):
        if not self.exists(owner, file_id):
            return None
        try:
            with open(self.replica_path(owner, file_id), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def state(self, owner, file_id, checksum):
        """Return one of UNAVAILABLE, MISSING, CORRUPTED, OK."""
        if not self.is_healthy():
            return "UNAVAILABLE"
        data = self.read_bytes(owner, file_id)
        if data is None:
            return "MISSING"
        if checksum and layout.sha256_hex(data) != checksum:
            return "CORRUPTED"
        return "OK"

    def write_bytes(self, owner, file_id, data):
        if not self.is_healthy():
            return False
        try:
            os.makedirs(os.path.join(self.directory, owner), exist_ok=True)
            layout.write_bytes_atomic(self.replica_path(owner, file_id), data)
        except OSError:
            return False
        return True

    def delete(self, owner, file_id):
        if not self.is_healthy():
            return False
        try:
            os.remove(self.replica_path(owner, file_id))
        except OSError:
            return False
        return True
