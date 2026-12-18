"""Access control rules for the four access modes."""

PERMISSION_LEVELS = ("writable", "readonly", "private")

_ALIASES = {
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
    "shared": "full",
    "full": "full",
}

_ALLOWED_OPERATIONS = {
    "full": frozenset({"read", "write", "delete", "search", "list"}),
    "writable": frozenset({"read", "write", "search", "list"}),
    "readonly": frozenset({"read", "search", "list"}),
    "private": frozenset(),
}


def normalize_permission(value):
    if value is None:
        return None
    return _ALIASES.get(str(value).strip().lower())


def check_access(user, owner, level, operation):
    """Return True when user may perform operation on a file owned by owner."""
    if user == owner:
        return True
    return operation in _ALLOWED_OPERATIONS.get(level, frozenset())
