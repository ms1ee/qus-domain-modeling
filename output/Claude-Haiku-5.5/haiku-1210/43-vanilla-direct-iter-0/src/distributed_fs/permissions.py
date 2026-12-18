"""Permission levels, access rules and persisted permission settings.

Rules:
  full      -> read, write, delete
  writable  -> read, write
  readonly  -> read
  private   -> nothing (owner only)
The owner of a file always has access to it.
"""

from distributed_fs.errors import PermissionDeniedError
from distributed_fs.filelock import FileLock
from distributed_fs.oplog import log_operation
from distributed_fs.paths import PERMISSIONS_FILE, read_json, write_json

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"

DEFAULT_LEVEL = "private"

GRANTS = {
    "full": frozenset({OP_READ, OP_WRITE, OP_DELETE}),
    "writable": frozenset({OP_READ, OP_WRITE}),
    "readonly": frozenset({OP_READ}),
    "private": frozenset(),
}


def is_granted(username, owner, level, operation):
    """Pure access decision (no logging)."""
    if username == owner:
        return True
    return operation in GRANTS.get(level, frozenset())


def require_permission(username, file_id, owner, level, operation):
    """Check access, record the check in the operation log, raise when denied."""
    granted = is_granted(username, owner, level, operation)
    log_operation(
        username,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if granted else "DENIED",
        f"operation={operation}; permission={level}",
    )
    if not granted:
        raise PermissionDeniedError("Permission denied.")


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_permission(file_id):
    return load_permissions().get(file_id, DEFAULT_LEVEL)


def set_permission(file_id, level):
    with FileLock("permissions"):
        data = load_permissions()
        data[file_id] = level
        write_json(PERMISSIONS_FILE, data)


def remove_permission(file_id):
    with FileLock("permissions"):
        data = load_permissions()
        data.pop(file_id, None)
        write_json(PERMISSIONS_FILE, data)
