"""Access levels and permission rules.

Levels: full (shared: read/write/delete for everyone), writable (read/write,
no delete for others), readonly (read only for others), private (owner only).
The owner always has complete access.
"""

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)

_ALIASES = {
    "writable": WRITABLE,
    "readonly": READONLY,
    "private": PRIVATE,
    "shared": FULL,
    "full": FULL,
}

_RULES = {
    "read": {FULL, WRITABLE, READONLY},
    "write": {FULL, WRITABLE},
    "delete": {FULL},
}


def normalize_permission(value):
    """Map a user-supplied permission name to a level, or None if invalid."""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def is_allowed(username, owner, level, operation):
    """Return True if `username` may perform `operation` on a file owned by `owner`."""
    if username == owner:
        return True
    return level in _RULES.get(operation, set())
