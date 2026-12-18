"""Access permission levels and verification rules."""

from distributed_fs.errors import DFSError

PERMISSION_FULL = "full"
PERMISSION_WRITABLE = "writable"
PERMISSION_READONLY = "readonly"
PERMISSION_PRIVATE = "private"

_CREATE_LEVELS = {
    "writable": PERMISSION_WRITABLE,
    "readonly": PERMISSION_READONLY,
    "private": PERMISSION_PRIVATE,
    "shared": PERMISSION_FULL,
    "full": PERMISSION_FULL,
}

# Actions allowed for non-owners by permission level. The owner always has access.
ALLOWED_ACTIONS = {
    PERMISSION_FULL: frozenset({"read", "write", "delete"}),
    PERMISSION_WRITABLE: frozenset({"read", "write"}),
    PERMISSION_READONLY: frozenset({"read"}),
    PERMISSION_PRIVATE: frozenset(),
}


def normalize_permission(level):
    """Validate a permission level given at file creation."""
    key = str(level).strip().lower()
    if key not in _CREATE_LEVELS:
        raise DFSError("Invalid permission. Use writable, readonly, or private.")
    return _CREATE_LEVELS[key]


def is_allowed(owner_id, user_id, level, action):
    """Return True if user_id may perform action ('read', 'write', 'delete') on a file."""
    if owner_id == user_id:
        return True
    return action in ALLOWED_ACTIONS.get(level, frozenset())
