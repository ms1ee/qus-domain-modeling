"""Permission levels and the persistent permission store (config/permissions.json).

Levels:
  full      - read, write and delete for everyone
  writable  - read and write for everyone, no deletion
  readonly  - read only
  private   - owner only
"""
from distributed_fs.config import (
    DEFAULT_PERMISSION,
    PERMISSION_LEVELS,
    PERMISSIONS_FILE,
    read_json,
    write_json_atomic,
)
from distributed_fs.locking import FileLock

PERMISSIONS_RESOURCE = "permissions"


def check_access(user, owner, operation, level):
    """Return True if ``user`` may perform ``operation`` on a file with ``level``."""
    if level == "full":
        return operation in ("read", "write", "delete")
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    if level == "private":
        return user == owner
    return False


class PermissionStore:
    """Stores file identifier -> permission level mappings in a JSON file."""

    @staticmethod
    def _load():
        data = read_json(PERMISSIONS_FILE, {})
        return data if isinstance(data, dict) else {}

    def get_level(self, identifier):
        level = self._load().get(identifier)
        return level if level in PERMISSION_LEVELS else DEFAULT_PERMISSION

    def set_level(self, identifier, level):
        if level not in PERMISSION_LEVELS:
            raise ValueError(f"Unknown permission level: {level}")
        with FileLock(PERMISSIONS_RESOURCE):
            data = self._load()
            data[identifier] = level
            write_json_atomic(PERMISSIONS_FILE, data)

    def remove(self, identifier):
        with FileLock(PERMISSIONS_RESOURCE):
            data = self._load()
            if identifier in data:
                del data[identifier]
                write_json_atomic(PERMISSIONS_FILE, data)
