"""Permission levels and access checks.

Levels:
  full      - everyone may read, write and delete
  writable  - everyone may read and write; only the owner may delete
  readonly  - everyone may read; only the owner may write or delete
  private   - only the owner may access
The owner always has full access.
"""
from distributed_fs.config_manager import VALID_PERMISSIONS, load_permissions, save_permissions
from distributed_fs.errors import DFSError
from distributed_fs.locking import resource_lock
from distributed_fs.logger import log_operation

DEFAULT_LEVEL = "private"
_PERM_LOCK = "permissions"
_BUSY_MESSAGE = "Permission store is busy. Please retry later."

OTHER_USER_ACCESS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


class PermissionManager:
    def get_level(self, fid):
        level = load_permissions().get(fid, DEFAULT_LEVEL)
        return level if level in VALID_PERMISSIONS else DEFAULT_LEVEL

    def set_level(self, fid, level):
        if level not in VALID_PERMISSIONS:
            raise DFSError("Invalid permission. Use one of: full, writable, readonly, private.")
        with resource_lock(_PERM_LOCK, wait=5.0, busy_message=_BUSY_MESSAGE):
            data = load_permissions()
            data[fid] = level
            save_permissions(data)

    def remove(self, fid):
        with resource_lock(_PERM_LOCK, wait=5.0, busy_message=_BUSY_MESSAGE):
            data = load_permissions()
            data.pop(fid, None)
            save_permissions(data)

    def check(self, user, owner, fid, operation):
        """Verify operation ('read', 'write', 'delete') and log the verification."""
        level = self.get_level(fid)
        allowed = user == owner or operation in OTHER_USER_ACCESS[level]
        verdict = "ALLOWED" if allowed else "DENIED"
        log_operation(user, "PERMISSION_CHECK", fid, verdict,
                      f"operation={operation} permission={level}")
        if not allowed:
            raise DFSError("Permission denied.")
        return level
