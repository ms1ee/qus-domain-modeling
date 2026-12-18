"""File metadata index (servers/metadata.json) and permissions (config/permissions.json)."""
from .constants import METADATA_FILE, PERMISSIONS_FILE
from .filelock import FileLock
from .jsonstore import load_json, save_json


class MetadataIndex:
    """Reads and transactionally updates file metadata and permissions."""

    @staticmethod
    def read():
        """Return (meta, perms). Reads are lock-free because writes are atomic."""
        meta = load_json(METADATA_FILE, {"files": {}})
        if not isinstance(meta, dict) or not isinstance(meta.get("files"), dict):
            meta = {"files": {}}
        perms = load_json(PERMISSIONS_FILE, {})
        if not isinstance(perms, dict):
            perms = {}
        return meta, perms

    def transaction(self, fn):
        """Run fn(meta, perms) under the index lock and persist the changes.

        If fn raises, nothing is saved.
        """
        with FileLock("index"):
            meta, perms = self.read()
            result = fn(meta, perms)
            save_json(METADATA_FILE, meta)
            save_json(PERMISSIONS_FILE, perms)
        return result
