"""Access permission levels and access checks.

Levels:
  full      - read, write and delete
  writable  - read and write, no deletion
  readonly  - read only
  private   - owner only
The owner always has full access.
"""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_RIGHTS = {
    "read": {"full", "writable", "readonly"},
    "write": {"full", "writable"},
    "delete": {"full"},
}


def is_valid_level(level):
    return level in PERMISSION_LEVELS


def check_access(user, owner, level, operation):
    """Return True if user may perform operation on a file owned by owner."""
    if user == owner:
        return True
    if level == "private" or level not in PERMISSION_LEVELS:
        return False
    return level in _RIGHTS.get(operation, set())
