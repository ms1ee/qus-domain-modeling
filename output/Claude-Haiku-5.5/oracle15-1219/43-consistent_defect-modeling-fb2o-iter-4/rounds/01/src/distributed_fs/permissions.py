"""Access permission levels and verification.

Levels:
  full      (alias: shared)  read, write and delete for everyone
  writable                   read and write for everyone, no delete
  readonly                   read for everyone; only the owner may write
  private                    only the owner may access
The owner always has complete access to their own files.
"""

from distributed_fs.config import PERMISSION_ALIASES
from distributed_fs.errors import FSError
from distributed_fs.logger import log_permission_check

ACTION_READ = "read"
ACTION_WRITE = "write"
ACTION_DELETE = "delete"


def normalize_permission(level):
    """Map a user supplied permission name to the stored level."""
    key = (level or "").strip().lower()
    if key not in PERMISSION_ALIASES:
        raise FSError("Invalid permission. Use one of: writable, readonly, private, shared.")
    return PERMISSION_ALIASES[key]


def is_allowed(action, requester, owner, level):
    """Pure access decision without logging."""
    if requester == owner:
        return True
    if level == "private":
        return False
    if action == ACTION_READ:
        return level in ("full", "writable", "readonly")
    if action == ACTION_WRITE:
        return level in ("full", "writable")
    if action == ACTION_DELETE:
        return level == "full"
    return False


def verify(requester, action, owner, file_name, level):
    """Verify access, log the verification, and raise when denied."""
    granted = is_allowed(action, requester, owner, level)
    log_permission_check(requester, action, file_name, level, granted)
    if not granted:
        raise FSError("Permission denied.")
