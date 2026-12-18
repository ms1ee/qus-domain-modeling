"""Permission management and access control.

Permission levels apply to non-owners:
  full      - read, write and delete
  writable  - read and write, no deletion
  readonly  - read only
  private   - no access for non-owners
The owner of a file always has access to it.
"""
from distributed_fs import config_store
from distributed_fs.errors import DFSError
from distributed_fs.oplog import log_permission_check

LEVEL_RIGHTS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def get_permission_level(file_id):
    """Permission level of a file; files without an entry are private."""
    return config_store.load_permissions().get(file_id, "private")


def check_access(user_id, owner, file_id, operation):
    """Verify an operation; raises DFSError('Permission denied.') when not allowed."""
    level = get_permission_level(file_id)
    if user_id == owner:
        granted = True
    else:
        granted = operation in LEVEL_RIGHTS.get(level, set())
    log_permission_check(user_id, operation, file_id, level, granted)
    if not granted:
        raise DFSError("Permission denied.", 403)
    return True
