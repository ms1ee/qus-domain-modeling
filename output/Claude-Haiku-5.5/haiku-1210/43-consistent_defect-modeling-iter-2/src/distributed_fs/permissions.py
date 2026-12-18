"""Access permission levels and permission storage.

Levels:
  shared   - everyone may read, write and delete
  writable - everyone may read and write, but not delete
  readonly - everyone may read only
  private  - only the owner may access
The owner always has full access.
"""
from distributed_fs.errors import DFSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import PERMISSIONS_FILE

SHARED = "shared"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"

LEVELS = (SHARED, WRITABLE, READONLY, PRIVATE)

_ALIASES = {
    "shared": SHARED,
    "full": SHARED,
    "writable": WRITABLE,
    "readonly": READONLY,
    "read-only": READONLY,
    "private": PRIVATE,
}

_RIGHTS = {
    SHARED: frozenset(("read", "write", "delete")),
    WRITABLE: frozenset(("read", "write")),
    READONLY: frozenset(("read",)),
    PRIVATE: frozenset(),
}


def normalize_level(text):
    """Return the canonical permission level, or None if invalid."""
    if text is None:
        return None
    return _ALIASES.get(str(text).strip().lower())


def is_allowed(level, operation, is_owner):
    """Return True when the operation is permitted for the given access context."""
    if is_owner:
        return True
    return operation in _RIGHTS.get(level, frozenset())


class PermissionStore:
    """Permission entries stored in config/permissions.json keyed by file id."""

    def __init__(self, path=PERMISSIONS_FILE):
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        """Return the permission level of a file (private when unknown)."""
        return normalize_level(self._load().get(file_id)) or PRIVATE

    def set(self, file_id, level):
        self._update(file_id, level)

    def remove(self, file_id):
        self._update(file_id, None)

    def _update(self, file_id, level):
        lock = FileLock("permissions", 60)
        if not lock.try_acquire(wait_seconds=5):
            raise DFSError("Permission store is busy, please retry later.")
        try:
            data = self._load()
            if level is None:
                data.pop(file_id, None)
            else:
                data[file_id] = level
            write_json(self.path, data)
        finally:
            lock.release()
