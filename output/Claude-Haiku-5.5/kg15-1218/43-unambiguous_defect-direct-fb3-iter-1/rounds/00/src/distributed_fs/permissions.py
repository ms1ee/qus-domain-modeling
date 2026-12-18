"""Permission model and access verification.

Levels:
  full      - everyone may read, write and delete
  writable  - everyone may read and write, only the owner may delete
  readonly  - everyone (owner included) may read; nobody may write;
              only the owner may delete
  private   - only the owner may access the file
"""

from distributed_fs.config import PERMISSION_LEVELS
from distributed_fs.oplog import log_operation


def is_allowed(level, is_owner, operation):
    """Pure rule check. `operation` is one of create, read, write, delete."""
    if level not in PERMISSION_LEVELS:
        return False
    if operation == "create":
        return True
    if operation == "read":
        return is_owner or level in ("full", "writable", "readonly")
    if operation == "write":
        if is_owner:
            return level != "readonly"
        return level in ("full", "writable")
    if operation == "delete":
        return is_owner or level == "full"
    return False


def verify(user, owner, level, operation, file_id):
    """Check permission and record the verification in the operation log."""
    allowed = is_allowed(level, user == owner, operation)
    log_operation(
        user,
        "PERMISSION_CHECK",
        file_id,
        "ALLOWED" if allowed else "DENIED",
        f"requested={operation} permission={level} owner={owner}",
    )
    return allowed
