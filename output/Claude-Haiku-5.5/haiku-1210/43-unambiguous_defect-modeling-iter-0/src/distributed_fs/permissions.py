"""Access permission levels and verification rules.

Levels:
  full      - read, write and delete by any user
  writable  - read and write by any user, no deletion by non-owners
  readonly  - read only for non-owners
  private   - accessible only by the owner
The owner of a file always has full access.
"""
from distributed_fs import operation_log as oplog
from distributed_fs.errors import ProxyError

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"


def is_allowed(operation, requester, owner, level):
    if requester == owner:
        return True
    if level not in PERMISSION_LEVELS or level == "private":
        return False
    if operation == "read":
        return level in ("full", "writable", "readonly")
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False


def verify_access(operation, requester, owner, level, target):
    """Verify access, record the verification in the log and raise if denied."""
    granted = is_allowed(operation, requester, owner, level)
    oplog.log_permission_check(requester, operation, target, level, granted)
    if not granted:
        raise ProxyError("Permission denied.", 403)
