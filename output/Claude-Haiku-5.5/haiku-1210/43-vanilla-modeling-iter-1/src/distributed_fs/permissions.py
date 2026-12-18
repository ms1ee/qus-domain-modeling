"""Access control for the four permission levels."""

from distributed_fs.logger import log_permission_check
from distributed_fs.settings import PERMISSION_LEVELS


def is_allowed(user, owner, level, operation):
    """Pure permission decision (does not write to the log).

    Levels:
      full      - owner and others may read, write and delete
      writable  - owner and others may read and write, not delete
      readonly  - owner has full access, others may only read
      private   - only the owner has access
    The owner always has full access to their own file.
    """
    if level not in PERMISSION_LEVELS:
        return False
    if user == owner:
        return True
    if level == "private":
        return False
    if operation == "read":
        return True
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False


def check_permission(user, owner, level, operation, target):
    """Verify permission and record the verification in the operation log."""
    granted = is_allowed(user, owner, level, operation)
    log_permission_check(user, operation, target, level, granted)
    return granted
