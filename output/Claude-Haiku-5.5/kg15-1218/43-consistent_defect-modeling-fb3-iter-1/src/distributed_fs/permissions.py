"""Access permission levels and checks."""

import os

from distributed_fs.config import PERMISSIONS_FILE, TEMP_DIR, load_json, save_json
from distributed_fs.locking import FileLock

LEVELS = ("full", "writable", "readonly", "private")
ALIASES = {"shared": "full"}
DEFAULT_LEVEL = "readonly"

ALLOWED_OPERATIONS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def normalize_level(value):
    """Return the canonical permission level or None if invalid."""
    if value is None:
        return None
    level = str(value).strip().lower()
    level = ALIASES.get(level, level)
    return level if level in ALLOWED_OPERATIONS else None


def check_access(owner, username, level, operation):
    """Return True when username may perform operation on a file owned by owner."""
    if username == owner:
        return True
    return operation in ALLOWED_OPERATIONS.get(level, set())


class PermissionStore:
    """Permission levels stored in config/permissions.json keyed by file id."""

    def __init__(self, timeout=60.0):
        self._lock_path = os.path.join(TEMP_DIR, "permissions.lock")
        self._timeout = timeout

    def get_level(self, file_id):
        data = load_json(PERMISSIONS_FILE, {})
        if not isinstance(data, dict):
            return DEFAULT_LEVEL
        return data.get(file_id, DEFAULT_LEVEL)

    def set_level(self, file_id, level):
        with FileLock(self._lock_path, timeout=self._timeout):
            data = load_json(PERMISSIONS_FILE, {})
            if not isinstance(data, dict):
                data = {}
            data[file_id] = level
            save_json(PERMISSIONS_FILE, data)

    def remove(self, file_id):
        with FileLock(self._lock_path, timeout=self._timeout):
            data = load_json(PERMISSIONS_FILE, {})
            if isinstance(data, dict) and file_id in data:
                del data[file_id]
                save_json(PERMISSIONS_FILE, data)
