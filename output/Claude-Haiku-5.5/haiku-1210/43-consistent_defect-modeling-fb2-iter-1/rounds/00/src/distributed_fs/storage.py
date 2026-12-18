"""Storage server directories and replica file access."""

import hashlib
import os

from distributed_fs import paths


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageServer:
    def __init__(self, server_id):
        self.server_id = server_id
        self.directory_path = paths.server_dir(server_id)

    def health_status(self):
        if os.path.isdir(self.directory_path) and os.access(
            self.directory_path, os.R_OK | os.W_OK
        ):
            return "healthy"
        return "unavailable"

    def ensure_directory(self):
        os.makedirs(self.directory_path, exist_ok=True)

    def replica_path(self, owner, file_key):
        return os.path.join(self.directory_path, owner, file_key)

    def has_replica(self, owner, file_key):
        return os.path.isfile(self.replica_path(owner, file_key))

    def read_replica(self, owner, file_key):
        try:
            with open(self.replica_path(owner, file_key), "r", encoding="utf-8", newline="") as handle:
                return handle.read()
        except (OSError, UnicodeDecodeError):
            return None

    def write_replica(self, owner, file_key, content):
        path = self.replica_path(owner, file_key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = f"{path}.{os.getpid()}.tmp"
        with open(tmp_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.replace(tmp_path, path)

    def remove_replica(self, owner, file_key):
        try:
            os.remove(self.replica_path(owner, file_key))
        except FileNotFoundError:
            pass
