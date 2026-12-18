"""Permission levels and access rules."""

from distributed_fs import settings

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}


def normalize_permission(value):
    """Return the canonical permission level, or None when invalid."""
    if not isinstance(value, str):
        return None
    level = _ALIASES.get(value.strip().lower())
    if level in settings.PERMISSION_LEVELS:
        return level
    return None


def is_allowed(username, owner, level, operation):
    """Decide whether a user may perform read/write/delete on a file.

    - The owner may do everything.
    - full (shared): everyone may read, write and delete.
    - writable: others may read and write, but not delete.
    - readonly: others may only read.
    - private: others have no access.
    """
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
