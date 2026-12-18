"""Storage server access: replicas live in servers/<name>/<owner>/<owner>_<file>."""

import hashlib
import os
import uuid

from distributed_fs import paths


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class StorageServer:
    def __init__(self, name):
        self.name = name
        self.root = paths.server_dir(name)

    def is_healthy(self):
        """Health check: the server directory must exist and be accessible."""
        return os.path.isdir(self.root) and os.access(self.root, os.R_OK | os.W_OK)

    def replica_path(self, owner, file_name):
        return os.path.join(self.root, owner, f"{owner}_{file_name}")

    def exists(self, owner, file_name):
        return self.is_healthy() and os.path.isfile(self.replica_path(owner, file_name))

    def read(self, owner, file_name):
        if not self.is_healthy():
            return None
        try:
            with open(self.replica_path(owner, file_name), "rb") as handle:
                return handle.read()
        except OSError:
            return None

    def write(self, owner, file_name, data):
        if not self.is_healthy():
            raise OSError(f"{self.name} is unavailable")
        user_dir = os.path.join(self.root, owner)
        os.makedirs(user_dir, exist_ok=True)
        path = self.replica_path(owner, file_name)
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.replace(tmp_path, path)

    def delete(self, owner, file_name):
        if not self.is_healthy():
            return
        try:
            os.remove(self.replica_path(owner, file_name))
        except OSError:
            pass

    def file_count(self):
        total = 0
        if not self.is_healthy():
            return 0
        for _, _, files in os.walk(self.root):
            total += len(files)
        return total
