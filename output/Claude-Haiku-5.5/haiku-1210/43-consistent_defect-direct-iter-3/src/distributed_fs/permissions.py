"""File permission levels and access checks.

Levels:
  full      (shared)   - everyone may read, write and delete
  writable             - everyone may read and write; only the owner may delete
  readonly             - everyone may read; only the owner may write or delete
  private              - only the owner may access

The owner always has full access to their own files.
"""

from distributed_fs.config import PERMISSIONS_FILE, PERMISSIONS_LOCK_FILE, load_json, save_json
from distributed_fs.locking import guard

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}


def normalize_level(value):
    """Return the canonical permission level for user input, or None if invalid."""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def is_allowed(level, operation, is_owner):
    """Return True if an operation ("read", "write", "delete") is allowed."""
    if is_owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


class PermissionStore:
    """Permission levels keyed by file identifier, stored in config/permissions.json."""

    def get_level(self, file_id):
        data = load_json(PERMISSIONS_FILE, {})
        level = data.get(file_id) if isinstance(data, dict) else None
        return level if level in LEVELS else DEFAULT_LEVEL

    def set_level(self, file_id, level):
        with guard(PERMISSIONS_LOCK_FILE):
            data = load_json(PERMISSIONS_FILE, {})
            if not isinstance(data, dict):
                data = {}
            data[file_id] = level
            save_json(PERMISSIONS_FILE, data)

    def remove(self, file_id):
        with guard(PERMISSIONS_LOCK_FILE):
            data = load_json(PERMISSIONS_FILE, {})
            if not isinstance(data, dict):
                data = {}
            data.pop(file_id, None)
            save_json(PERMISSIONS_FILE, data)
