"""File metadata index stored in servers/metadata.json."""

import os

from distributed_fs import paths
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json


class MetadataStore:
    def __init__(self, timeout):
        self.timeout = float(timeout)
        self.lock_path = os.path.join(paths.TEMP_DIR, "metadata.lock")

    def load(self):
        data = read_json(paths.METADATA_FILE, {})
        files = data.get("files", {}) if isinstance(data, dict) else {}
        return files if isinstance(files, dict) else {}

    def update(self, mutate):
        lock = FileLock(self.lock_path, "metadata", True, self.timeout)
        lock.acquire(wait=5.0)
        try:
            files = self.load()
            result = mutate(files)
            write_json(paths.METADATA_FILE, {"files": files})
            return result
        finally:
            lock.release()
