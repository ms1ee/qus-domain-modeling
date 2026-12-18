"""Permission levels and access control rules.

Levels for non-owners:
  full     - read, write and delete
  writable - read and write (no deletion)
  readonly - read only
  private  - no access
The owner of a file always has full access to it.
"""
from distributed_fs.errors import DFSError
from distributed_fs.logger import log_operation

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

READ = "READ"
WRITE = "WRITE"
DELETE = "DELETE"


def normalize_permission(value):
    level = str(value or "").strip().lower()
    if level not in PERMISSION_LEVELS:
        raise DFSError("Invalid permission. Choose one of: full, writable, readonly, private.")
    return level


def can_access(user, owner, level, operation):
    """Pure access decision without logging."""
    if user == owner:
        return True
    if level == "full":
        return operation in (READ, WRITE, DELETE)
    if level == "writable":
        return operation in (READ, WRITE)
    if level == "readonly":
        return operation == READ
    return False


def check_permission(user, owner, file_name, level, operation):
    """Verify access and record the verification in the operation log."""
    granted = can_access(user, owner, level, operation)
    log_operation(
        user,
        "PERMISSION_CHECK",
        file_name,
        "GRANTED" if granted else "DENIED",
        f"operation={operation} permission={level} owner={owner}",
    )
    return granted
