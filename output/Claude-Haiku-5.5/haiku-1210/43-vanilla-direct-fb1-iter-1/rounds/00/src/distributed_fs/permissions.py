"""Access control rules for the four permission levels.

Owners always have full control of their own files. Other users are governed
by the file's permission level:
  full      -> read, write, delete
  writable  -> read, write
  readonly  -> read
  private   -> nothing
"""

from distributed_fs.errors import FSError
from distributed_fs.oplog import log_operation

READ = "read"
WRITE = "write"
DELETE = "delete"

_LEVEL_RIGHTS = {
    "full": (READ, WRITE, DELETE),
    "writable": (READ, WRITE),
    "readonly": (READ,),
    "private": (),
}


def is_allowed(username, meta, operation):
    """Return True if username may perform operation on the file described by meta."""
    if meta.get("owner") == username:
        return True
    return operation in _LEVEL_RIGHTS.get(meta.get("permission"), ())


def check_access(username, file_id, meta, operation):
    """Verify access, record the verification in the operation log, and raise if denied."""
    level = meta.get("permission")
    granted = is_allowed(username, meta, operation)
    detail = "operation=%s permission=%s owner=%s" % (operation, level, meta.get("owner"))
    log_operation(username, "PERMISSION_CHECK", file_id, "GRANTED" if granted else "DENIED", detail)
    if not granted:
        raise FSError("Permission denied.")
