"""Access control: permission levels and per-operation verification."""

from distributed_fs import oplog
from distributed_fs.errors import FSError

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}


def normalize_level(value):
    """Return the canonical permission level, or None if the value is invalid."""
    return _ALIASES.get(str(value).lower())


def is_allowed(operation, user, owner, level):
    """Return True if user may perform operation ('read', 'write', 'delete')."""
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False  # private: owner only


def verify(user, operation, file_id, owner, level):
    """Verify access, log the verification result, and raise if denied."""
    allowed = is_allowed(operation, user, owner, level)
    oplog.record(
        user,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation} permission={level}",
    )
    if not allowed:
        raise FSError("Permission denied.")
