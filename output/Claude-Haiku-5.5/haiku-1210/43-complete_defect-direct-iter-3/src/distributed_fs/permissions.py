"""Permission levels and access checks.

Levels:
  full      - everyone may read, write and delete.
  writable  - everyone may read and write; nobody may delete.
  readonly  - everyone may read; nobody may write or delete.
  private   - only the owner may read, write and delete.
"""

from distributed_fs import oplog
from distributed_fs.errors import FSError

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"

_OPERATIONS_BY_LEVEL = {
    FULL: {OP_READ, OP_WRITE, OP_DELETE},
    WRITABLE: {OP_READ, OP_WRITE},
    READONLY: {OP_READ},
    PRIVATE: {OP_READ, OP_WRITE, OP_DELETE},
}


def is_allowed(level, is_owner, operation):
    if level not in _OPERATIONS_BY_LEVEL:
        return False
    if operation not in _OPERATIONS_BY_LEVEL[level]:
        return False
    if level == PRIVATE:
        return is_owner
    return True


def check_access(username, owner, file_id, level, operation, log=True):
    """Verify access; log the verification and raise FSError when denied."""
    granted = is_allowed(level, username == owner, operation)
    if log:
        oplog.log_operation(
            username,
            "PERMISSION_CHECK",
            file_id,
            "GRANTED" if granted else "DENIED",
            "operation=%s permission=%s" % (operation, level),
        )
    if not granted:
        raise FSError("Permission denied.")
    return True
