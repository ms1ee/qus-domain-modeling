"""File permission levels and access rules.

Levels stored with each file:
  full     - shared: complete access including deletion for everybody
  writable - read and write, no deletion
  readonly - read only
  private  - owner only
The owner always has complete access.
"""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

PERMISSION_ALIASES = {
    "shared": "full",
    "full": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

OPERATION_RIGHTS = {
    "read": {"full", "writable", "readonly"},
    "write": {"full", "writable"},
    "delete": {"full"},
}


def normalize_permission(value):
    """Map a user-supplied permission name to a stored level; raise ValueError if invalid."""
    key = (value or "").strip().lower()
    if key not in PERMISSION_ALIASES:
        raise ValueError(f"invalid permission: {value}")
    return PERMISSION_ALIASES[key]


def check_permission(username, owner, level, operation):
    """Return True if username may perform operation on a file."""
    if not username:
        return False
    if username == owner:
        return True
    return level in OPERATION_RIGHTS.get(operation, set())
