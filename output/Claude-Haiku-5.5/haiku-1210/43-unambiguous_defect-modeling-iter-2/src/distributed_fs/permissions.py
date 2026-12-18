"""Access permission levels stored in config/permissions.json (file identifier -> level)."""

from distributed_fs.config import (
    DEFAULT_PERMISSION,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    DFSError,
    read_json,
    write_json,
)

# Rights granted to users other than the owner. The owner always has every right.
#   full      : read, write, delete
#   writable  : read, write (no deletion)
#   readonly  : read only
#   private   : owner only
LEVEL_RIGHTS = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}


class PermissionManager:
    def __init__(self, path=PERMISSIONS_FILE):
        self.path = path

    def _load(self):
        data = read_json(self.path, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, identifier):
        level = self._load().get(identifier, DEFAULT_PERMISSION)
        return level if level in PERMISSION_LEVELS else DEFAULT_PERMISSION

    def set_level(self, identifier, level):
        if level not in PERMISSION_LEVELS:
            raise DFSError("Invalid permission level. Use full, writable, readonly or private.")
        data = self._load()
        data[identifier] = level
        write_json(self.path, data)

    def remove(self, identifier):
        data = self._load()
        if identifier in data:
            del data[identifier]
            write_json(self.path, data)

    @staticmethod
    def is_allowed(username, owner, level, operation):
        """operation is one of 'read', 'write', 'delete'."""
        if username == owner:
            return True
        return operation in LEVEL_RIGHTS.get(level, frozenset())
