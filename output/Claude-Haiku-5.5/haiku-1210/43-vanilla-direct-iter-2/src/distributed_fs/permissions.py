"""Access permission levels and permission storage (config/permissions.json)."""

from distributed_fs import config
from distributed_fs.fileio import load_json, save_json

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"

# Operations allowed to a non-owner for each level. The owner always has access.
_NON_OWNER_OPERATIONS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def is_allowed(level, is_owner, operation):
    """Return True if a user may perform operation on a file with this level."""
    if is_owner:
        return True
    return operation in _NON_OWNER_OPERATIONS.get(level, set())


class PermissionStore:
    """Maps file identifiers to permission levels."""

    def __init__(self, path=config.PERMISSIONS_FILE):
        self.path = path

    def _load(self):
        data = load_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get(self, file_id):
        level = self._load().get(file_id)
        return level if level in LEVELS else DEFAULT_LEVEL

    def set(self, file_id, level):
        data = self._load()
        data[file_id] = level
        save_json(self.path, data)

    def remove(self, file_id):
        data = self._load()
        if file_id in data:
            del data[file_id]
            save_json(self.path, data)
