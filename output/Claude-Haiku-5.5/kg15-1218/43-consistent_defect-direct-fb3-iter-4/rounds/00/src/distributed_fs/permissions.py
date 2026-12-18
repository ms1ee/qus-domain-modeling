"""Access control rules.

Stored levels: full (shared), writable, readonly, private.
- The owner always has complete access.
- full:     others may read, write and delete.
- writable: others may read and write, not delete.
- readonly: others may read only.
- private:  others have no access.
"""

from .errors import FSError

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_INPUT_ALIASES = {
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
    "shared": "full",
    "full": "full",
}

_ALLOWED_FOR_OTHERS = {
    "read": {"full", "writable", "readonly"},
    "write": {"full", "writable"},
    "delete": {"full"},
}


def normalize_permission(value):
    """Convert a user-supplied permission name to a stored level."""
    key = (value or "").strip().lower()
    if key not in _INPUT_ALIASES:
        raise FSError("Invalid permission. Use writable, readonly, or private (or shared).")
    return _INPUT_ALIASES[key]


def is_allowed(operation, username, owner, level):
    """Return True when username may perform operation on a file."""
    if username == owner:
        return True
    allowed_levels = _ALLOWED_FOR_OTHERS.get(operation)
    if allowed_levels is None:
        return False
    return level in allowed_levels
