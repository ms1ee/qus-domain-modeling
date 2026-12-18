"""Permission levels and access-control decisions."""
from distributed_fs.config import PERMISSION_ALIASES, PERMISSION_LEVELS, FSError


def normalize_permission(value):
    level = str(value).lower()
    level = PERMISSION_ALIASES.get(level, level)
    if level not in PERMISSION_LEVELS:
        raise FSError("Invalid permission. Use writable, readonly, private, or full.")
    return level


def is_allowed(username, owner, permission, operation):
    """Decide whether a user may perform an operation on a file.

    operation is one of: read, write, delete, search, list.
    - The owner always has complete access.
    - full (shared): complete access including delete for everyone.
    - writable: read and write, no delete.
    - readonly: read only.
    - private: owner only.
    """
    if username == owner:
        return True
    if permission == "full":
        return True
    if permission == "writable":
        return operation in ("read", "write", "search", "list")
    if permission == "readonly":
        return operation in ("read", "search", "list")
    return False
