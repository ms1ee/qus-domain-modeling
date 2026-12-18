"""Access control rules and permission verification logging."""
from distributed_fs.logger import log_event

OP_READ = "READ"
OP_WRITE = "WRITE"
OP_DELETE = "DELETE"

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
VALID_PERMISSIONS = (FULL, WRITABLE, READONLY, PRIVATE)

_ALIASES = {
    "full": FULL,
    "shared": FULL,
    "writable": WRITABLE,
    "readonly": READONLY,
    "read-only": READONLY,
    "private": PRIVATE,
}


def normalize_permission(value):
    """Return the canonical permission level, or None if invalid."""
    if value is None:
        return None
    return _ALIASES.get(str(value).strip().lower())


def describe_permission(level):
    if level == FULL:
        return "shared(full)"
    return str(level)


def is_allowed(user, owner, level, operation):
    """Owner always has access. Others depend on the file's permission level.

    full (shared): read, write, delete
    writable:      read, write
    readonly:      read
    private:       none (owner only)
    """
    if user == owner:
        return True
    if level == FULL:
        return True
    if level == WRITABLE:
        return operation in (OP_READ, OP_WRITE)
    if level == READONLY:
        return operation == OP_READ
    return False


def check_permission(user, owner, level, operation, target):
    allowed = is_allowed(user, owner, level, operation)
    log_event(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation}; permission={level}; owner={owner}",
    )
    return allowed
