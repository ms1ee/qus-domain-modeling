"""File access control.

Permission levels:
  full      - everybody may read and write; only the owner may delete.
  writable  - everybody may read and write; nobody may delete.
  readonly  - everybody may read; nobody may write or delete.
  private   - only the owner may read, write or delete.
"""
from distributed_fs.logger import log_permission_check

PERMISSIONS = ("full", "writable", "readonly", "private")


def can_access(user, owner, permission, operation):
    """Pure permission decision (no logging)."""
    is_owner = user == owner
    if permission == "private":
        return is_owner
    if operation == "read":
        return True
    if operation == "write":
        return permission in ("full", "writable")
    if operation == "delete":
        return permission == "full" and is_owner
    return False


def check_permission(user, owner, file_name, permission, operation):
    """Verify permission and record the verification in the operation log."""
    allowed = can_access(user, owner, permission, operation)
    log_permission_check(user, operation, f"{owner}_{file_name}", permission, allowed)
    return allowed
