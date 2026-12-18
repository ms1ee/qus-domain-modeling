"""File index (owner, size, checksum) and permission storage.

Permissions are stored in config/permissions.json (file identifier -> level).
The file index is stored in servers/index.json (file identifier -> metadata).
"""

import os

from distributed_fs import paths
from distributed_fs.filelock import FileLock
from distributed_fs.jsonio import read_json, write_json


class MetadataStore:
    def __init__(self):
        self.lock_path = os.path.join(paths.TEMP_DIR, "metadata.lock")

    def snapshot(self):
        """Return (index, permissions) as currently stored on disk."""
        index = read_json(paths.INDEX_FILE, {})
        perms = read_json(paths.PERMISSIONS_FILE, {})
        if not isinstance(index, dict):
            index = {}
        if not isinstance(perms, dict):
            perms = {}
        return index, perms

    def update(self, mutate):
        """Apply ``mutate(index, perms)`` under a lock and persist the result.

        If ``mutate`` raises, nothing is written.
        """
        with FileLock(self.lock_path, exclusive=True, wait=5.0):
            index, perms = self.snapshot()
            result = mutate(index, perms)
            write_json(paths.INDEX_FILE, index)
            write_json(paths.PERMISSIONS_FILE, perms)
        return result
