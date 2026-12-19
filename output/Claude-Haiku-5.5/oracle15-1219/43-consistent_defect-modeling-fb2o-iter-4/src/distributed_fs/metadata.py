"""File metadata index stored in servers/index.json.

Each record contains the owner, permission level, timestamps, size and the
SHA-256 checksum that every replica must match.
"""

import os

from distributed_fs.config import INDEX_FILE, TEMP_DIR, read_json, write_json
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock

INDEX_LOCK_FILE = os.path.join(TEMP_DIR, "index.lock")


class MetadataStore:
    def __init__(self, path=INDEX_FILE, lock_path=INDEX_LOCK_FILE):
        self.path = path
        self.lock_path = lock_path

    def load(self):
        """Return a dict of file_id -> metadata record."""
        data = read_json(self.path, {})
        files = data.get("files", {}) if isinstance(data, dict) else {}
        return files if isinstance(files, dict) else {}

    def update(self, mutate):
        """Apply ``mutate(files)`` under the index lock and persist the result."""
        lock = FileLock(self.lock_path, owner=str(os.getpid()))
        if not lock.acquire(wait=5.0):
            raise FSError("Metadata store is busy, please retry later.")
        try:
            files = self.load()
            result = mutate(files)
            write_json(self.path, {"files": files})
            return result
        finally:
            lock.release()
