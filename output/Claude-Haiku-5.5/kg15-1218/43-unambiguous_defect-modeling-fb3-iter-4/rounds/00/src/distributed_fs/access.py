"""File access modes and permission verification."""
from distributed_fs.logger import log_operation

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")


def check_access(username, owner, level, operation):
    """Return True if username may perform operation ('read', 'write', 'delete') on a file.

    - full: read, write and delete.
    - writable: read and write, no delete.
    - readonly: read only.
    - private: only the file owner, for every operation.
    """
    if level not in PERMISSION_LEVELS:
        return False
    if level == "private":
        return username == owner
    if operation == "read":
        return True
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False


def log_permission_check(username, operation, target, level, granted):
    """Record a permission verification in the operation log."""
    log_operation(
        username,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"operation={operation} permission={level}",
    )
