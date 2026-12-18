"""Access control rules.

The permission level applies to users other than the file owner. The owner
always has full control of their own file.

  full      - everyone may read, write and delete
  writable  - everyone may read and write, nobody else may delete
  readonly  - everyone may read, nobody else may write or delete
  private   - only the owner may access the file
"""
from distributed_fs.errors import DFSError
from distributed_fs.oplog import log_operation

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "readonly"


def is_allowed(user, owner, level, action):
    """Pure permission rule. action is one of READ, WRITE, DELETE."""
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return action in ("READ", "WRITE")
    if level == "readonly":
        return action == "READ"
    return False


def check_permission(user, owner, level, action, target):
    """Verify permission, record it in the operation log, and raise if denied."""
    allowed = is_allowed(user, owner, level, action)
    log_operation(
        user,
        "PERMISSION_CHECK",
        target=target,
        permission=level,
        verification="GRANTED" if allowed else "DENIED",
        result=f"{action}_FILE",
    )
    if not allowed:
        raise DFSError("Permission denied.")
