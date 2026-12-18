"""File metadata index (owner, permission, size, hash, replica states) stored in servers/metadata.json."""

import contextlib

from distributed_fs.errors import FSError
from distributed_fs.locking import ResourceLock
from distributed_fs.paths import METADATA_FILE
from distributed_fs.util import read_json, write_json_atomic


class MetadataStore:
    LOCK_NAME = "metadata"

    def __init__(self, timeout):
        self.timeout = timeout

    def snapshot(self):
        data = read_json(METADATA_FILE, {"files": {}})
        if not isinstance(data, dict):
            data = {"files": {}}
        if not isinstance(data.get("files"), dict):
            data["files"] = {}
        return data

    @contextlib.contextmanager
    def transaction(self):
        """Exclusive read-modify-write of the metadata. Saved only if the block completes."""
        lock = ResourceLock(self.LOCK_NAME, self.timeout)
        if not lock.acquire_blocking():
            raise FSError("Metadata is busy, please retry later.")
        try:
            data = self.snapshot()
            yield data
            write_json_atomic(METADATA_FILE, data)
        finally:
            lock.release()
