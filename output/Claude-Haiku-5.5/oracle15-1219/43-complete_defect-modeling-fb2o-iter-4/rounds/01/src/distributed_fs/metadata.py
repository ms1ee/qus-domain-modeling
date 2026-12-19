"""File metadata store (config/permissions.json), guarded by a file lock.

Each entry is keyed by file identifier ``{owner_id}_{file_name}`` and holds
the owner, display name, permission level, size, checksum and replica list.
"""
import os
import uuid

from distributed_fs import config, paths
from distributed_fs.errors import FSError
from distributed_fs.locking import FileLock


class FileMetadataStore:
    def __init__(self, path=paths.PERMISSIONS_FILE, timeout=30):
        self.path = path
        self.timeout = timeout

    def _acquire(self):
        lock = FileLock("metadata", f"meta-{os.getpid()}-{uuid.uuid4().hex[:6]}", self.timeout)
        if not lock.acquire(wait=10):
            raise FSError("System busy, please retry later.")
        return lock

    def snapshot(self):
        """Return a copy of all metadata entries."""
        lock = self._acquire()
        try:
            return config.read_json(self.path, {})
        finally:
            lock.release()

    def transact(self, operation):
        """Run ``operation(data)`` under the lock and persist the mutated data."""
        lock = self._acquire()
        try:
            data = config.read_json(self.path, {})
            result = operation(data)
            config.write_json(self.path, data)
            return result
        finally:
            lock.release()
