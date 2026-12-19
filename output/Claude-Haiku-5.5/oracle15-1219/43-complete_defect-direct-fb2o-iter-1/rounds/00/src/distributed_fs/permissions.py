"""Access control for the four file permission levels.

Levels:
  full     - owner and other users may read, write and delete
  writable - owner and other users may read and write, but not delete
  readonly - owner may read and write; other users may only read
  private  - only the owner may access the file
The owner always has every permission.
"""
from distributed_fs.logger import operation_logger

LEVELS = ("full", "writable", "readonly", "private")
OPERATIONS = ("read", "write", "delete")


def is_allowed(username, owner, level, operation):
    """Return True if username may perform operation on a file with the given level."""
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def verify_permission(username, owner, file_id, level, operation):
    """Check permission and record the verification in the operation log."""
    allowed = is_allowed(username, owner, level, operation)
    operation_logger.log(
        username, "PERMISSION_CHECK", file_id,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation}, permission={level}")
    return allowed
