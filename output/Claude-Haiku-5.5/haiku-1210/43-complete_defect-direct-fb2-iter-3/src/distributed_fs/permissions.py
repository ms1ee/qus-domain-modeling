"""Access control for the four permission levels.

Levels:
  full      - everyone may read, write and delete
  writable  - everyone may read and write, only the owner may delete
  readonly  - everyone may read, only the owner may write or delete
  private   - only the owner may access the file
The owner always has every right on their own file.
"""

from distributed_fs.errors import PermissionDenied
from distributed_fs.oplog import log_operation

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"


def is_allowed(user, owner, permission, operation):
    if user == owner:
        return True
    if permission == "private":
        return False
    if operation == OP_READ:
        return permission in ("full", "writable", "readonly")
    if operation == OP_WRITE:
        return permission in ("full", "writable")
    if operation == OP_DELETE:
        return permission == "full"
    return False


def enforce(user, owner, permission, operation, target):
    """Verify access, log the verification and raise PermissionDenied if refused."""
    allowed = is_allowed(user, owner, permission, operation)
    log_operation(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation} permission={permission} owner={owner}",
    )
    if not allowed:
        raise PermissionDenied()
    return True
