"""Permission levels and access rules."""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "read-only": "readonly",
    "private": "private",
}

# Operations granted to non-owners for each permission level.
_GRANTS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def normalize_permission(value):
    """Return the canonical permission level or None if the value is invalid."""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def is_allowed(requester, owner, level, operation):
    """Owners always have access; other users are limited by the file's permission level."""
    if requester == owner:
        return True
    return operation in _GRANTS.get(level, set())
