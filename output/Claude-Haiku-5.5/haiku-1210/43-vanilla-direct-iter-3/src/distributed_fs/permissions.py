"""Access levels and permission checks."""
from distributed_fs import oplog
from distributed_fs.errors import FSError

LEVELS = ("full", "writable", "readonly", "private")


def is_valid_level(level):
    return level in LEVELS


def can_access(user, owner, level, op):
    """Pure permission rule.

    - The owner always has complete access to their own file.
    - full: everyone may read, write and delete.
    - writable: everyone may read and write, but not delete.
    - readonly: everyone may only read.
    - private: only the owner may access.
    """
    if user == owner:
        return True
    if level == "private":
        return False
    if level == "full":
        return op in ("read", "write", "delete")
    if level == "writable":
        return op in ("read", "write")
    if level == "readonly":
        return op == "read"
    return False


def authorize(user, owner, level, op, target):
    """Check access, record the verification in the operation log, and raise if denied."""
    granted = can_access(user, owner, level, op)
    oplog.log(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"operation={op} level={level} owner={owner}",
    )
    if not granted:
        raise FSError("Permission denied.")
