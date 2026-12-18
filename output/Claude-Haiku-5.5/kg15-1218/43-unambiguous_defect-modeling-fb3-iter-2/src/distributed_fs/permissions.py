"""Access permission storage (config/permissions.json) and checks.

Levels:
  full      - read, write, delete for everyone
  writable  - read and write for everyone, no deletion for non-owners
  readonly  - read only for non-owners
  private   - owner only
The owner of a file always has full access.
"""
from distributed_fs.errors import PermissionDenied
from distributed_fs.jsonstore import read_json, update_json
from distributed_fs.logger import log_operation
from distributed_fs.paths import PERMISSIONS_FILE

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"
LOCK_NAME = "permissions"

_ALLOWED_FOR_NON_OWNER = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def get_level(key):
    """Return the permission level of a file identifier."""
    table = read_json(PERMISSIONS_FILE, {})
    level = table.get(key) if isinstance(table, dict) else None
    return level if level in LEVELS else DEFAULT_LEVEL


def set_level(key, level):
    if level not in LEVELS:
        raise ValueError("Invalid permission level: %s" % level)
    update_json(PERMISSIONS_FILE, LOCK_NAME, {},
                lambda d: d.__setitem__(key, level))


def remove_level(key):
    update_json(PERMISSIONS_FILE, LOCK_NAME, {},
                lambda d: d.pop(key, None))


def is_allowed(username, owner, level, action):
    """Pure check: may `username` perform `action` on a file with this owner/level?"""
    if username == owner:
        return True
    return action in _ALLOWED_FOR_NON_OWNER.get(level, set())


def enforce(username, owner, key, action, operation):
    """Verify permission, log the verification, and raise PermissionDenied on failure."""
    level = get_level(key)
    granted = is_allowed(username, owner, level, action)
    log_operation(username, "PERMISSION_CHECK(%s)" % operation, key, level,
                  "GRANTED" if granted else "DENIED")
    if not granted:
        raise PermissionDenied()
