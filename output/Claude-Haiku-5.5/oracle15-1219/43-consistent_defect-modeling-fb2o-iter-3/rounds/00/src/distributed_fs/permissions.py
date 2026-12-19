"""File permission levels and access rules."""

from distributed_fs.errors import FSError

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"

_ALIASES = {
    "full": FULL,
    "shared": FULL,
    "writable": WRITABLE,
    "readonly": READONLY,
    "read-only": READONLY,
    "private": PRIVATE,
}


def normalize_permission(value):
    """Convert a user supplied permission name to a stored permission level."""
    key = str(value).strip().lower()
    if key not in _ALIASES:
        raise FSError("Invalid permission. Use writable, readonly, or private (shared is also accepted).")
    return _ALIASES[key]


def is_allowed(operation, username, owner, level):
    """Return True when ``username`` may perform ``operation`` on a file.

    - The owner always has full access.
    - full (shared): everyone may read, write and delete.
    - writable: everyone may read and write, only the owner may delete.
    - readonly: everyone may read, only the owner may write or delete.
    - private: only the owner may access.
    """
    if username == owner:
        return True
    if level == FULL:
        return True
    if level == WRITABLE:
        return operation in (OP_READ, OP_WRITE)
    if level == READONLY:
        return operation == OP_READ
    return False
