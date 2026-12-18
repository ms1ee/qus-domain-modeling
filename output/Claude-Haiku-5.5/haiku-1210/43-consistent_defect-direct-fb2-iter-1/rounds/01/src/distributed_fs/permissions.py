"""File access permissions stored in config/permissions.json.

Levels:
  full      (alias: shared)  - read, write and delete by everyone
  writable                   - read and write by everyone, delete by owner only
  readonly                   - read by everyone, write and delete by owner only
  private                    - owner only
The owner always has full access.
"""

from distributed_fs import config
from distributed_fs.config import load_json, save_json
from distributed_fs.locking import file_lock

LOCK_NAME = "permissions"
LOCK_TIMEOUT = 5.0
LEVELS = ("full", "writable", "readonly", "private")
ALIASES = {"shared": "full"}
DEFAULT_LEVEL = "private"


def normalize_level(value):
    """Return the canonical permission level or raise ValueError."""
    level = (value or "").strip().lower()
    level = ALIASES.get(level, level)
    if level not in LEVELS:
        raise ValueError("invalid permission: %r" % value)
    return level


def _load():
    data = load_json(config.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def set_permission(identifier, level):
    """Store the permission level of a file identifier."""
    level = normalize_level(level)
    with file_lock(LOCK_NAME, exclusive=True, timeout=LOCK_TIMEOUT):
        data = _load()
        data[identifier] = level
        save_json(config.PERMISSIONS_FILE, data)


def get_permission(identifier):
    """Return the permission level of a file identifier."""
    with file_lock(LOCK_NAME, exclusive=False, timeout=LOCK_TIMEOUT):
        return _load().get(identifier, DEFAULT_LEVEL)


def remove_permission(identifier):
    """Remove the permission entry of a file identifier."""
    with file_lock(LOCK_NAME, exclusive=True, timeout=LOCK_TIMEOUT):
        data = _load()
        if identifier in data:
            del data[identifier]
            save_json(config.PERMISSIONS_FILE, data)


def is_allowed(username, owner, level, operation):
    """Return True if username may perform operation (read/write/delete)."""
    if username == owner:
        return True
    if operation == "read":
        return level in ("full", "writable", "readonly")
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False
