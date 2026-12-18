"""Access control rules for the four permission levels."""

from distributed_fs.config import PERMISSION_LEVELS
from distributed_fs.errors import FSError
from distributed_fs.logger import log_operation


def is_valid_level(level):
    return level in PERMISSION_LEVELS


def is_allowed(user, owner, level, operation):
    """Decide whether user may perform operation (read, write, delete) on a file.

    - The owner may always perform any operation.
    - full: every user may read, write and delete.
    - writable: every user may read and write, but not delete.
    - readonly: every user may only read.
    - private: only the owner may access.
    """
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def verify(user, owner, level, operation, target):
    """Check access, record the verification in the operation log, and raise if denied."""
    granted = is_allowed(user, owner, level, operation)
    log_operation(
        user, "PERMISSION_CHECK", target, "GRANTED" if granted else "DENIED",
        f"operation={operation} permission={level} owner={owner}",
    )
    if not granted:
        raise FSError("Permission denied.")
