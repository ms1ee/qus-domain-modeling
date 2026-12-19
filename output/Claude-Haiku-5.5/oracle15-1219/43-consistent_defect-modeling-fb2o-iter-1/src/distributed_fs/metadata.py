"""File index (identifiers, owners, permission levels, checksums, replica locations)."""

import os

from distributed_fs.config import LOCK_WAIT_SECONDS, PERMISSIONS_FILE, TEMP_DIR
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json


class FileIndex:
    """Stores file records in config/permissions.json, keyed by file identifier."""

    def __init__(self):
        self._lock = FileLock(os.path.join(TEMP_DIR, "index.lock"))

    @staticmethod
    def make_identifier(owner, file_name):
        return f"{owner}_{file_name}"

    def read(self):
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def resolve(self, requester, file_name, data=None):
        """Own file first, otherwise another user's file with the same name."""
        if data is None:
            data = self.read()
        own = self.make_identifier(requester, file_name)
        if own in data:
            return own
        matches = sorted(
            key for key, record in data.items()
            if isinstance(record, dict) and record.get("file_name") == file_name
        )
        return matches[0] if matches else None

    def update(self, mutator):
        """Apply mutator(data) under the index lock and persist the result."""
        if not self._lock.acquire(wait=LOCK_WAIT_SECONDS):
            raise FSError("Metadata store is busy. Please retry later.")
        try:
            data = self.read()
            result = mutator(data)
            write_json(PERMISSIONS_FILE, data)
            return result
        finally:
            self._lock.release()
