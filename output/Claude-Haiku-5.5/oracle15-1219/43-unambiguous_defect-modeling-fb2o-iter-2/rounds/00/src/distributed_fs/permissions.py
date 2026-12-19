"""Permission levels, access rules and their persistent storage."""

from distributed_fs.common import PERMISSION_LEVELS, PERMISSIONS_FILE, read_json, write_json
from distributed_fs.errors import FSError

# Rules for users who are not the file owner. The owner always has full rights.
LEVEL_ACTIONS = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}


def validate_level(level):
    if level not in PERMISSION_LEVELS:
        raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")


def is_allowed(user, owner, level, action):
    """Return True if `user` may perform `action` (read/write/delete) on a file."""
    if user == owner:
        return True
    return action in LEVEL_ACTIONS.get(level, frozenset())


class PermissionStore:
    """Permission levels keyed by file identifier, stored in config/permissions.json."""

    def __init__(self, path=PERMISSIONS_FILE):
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, fid):
        return self._load().get(fid)

    def set_level(self, fid, level):
        data = self._load()
        data[fid] = level
        write_json(self.path, data)

    def remove(self, fid):
        data = self._load()
        if fid in data:
            del data[fid]
            write_json(self.path, data)
