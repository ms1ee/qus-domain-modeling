"""Four-level access control with verification logged to the operation log.

Levels:
  full     - read, write and delete for everyone
  writable - read and write, no delete
  readonly - read only
  private  - owner only
The owner of a file always has full access.
"""

from distributed_fs.paths import PERMISSIONS_FILE
from distributed_fs.utils import read_json, write_json_atomic
from distributed_fs.locks import ResourceLock
from distributed_fs.errors import PermissionDenied, ValidationError
from distributed_fs.oplog import log_operation

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)
DEFAULT_LEVEL = PRIVATE

ALLOWED_OPERATIONS = {
    FULL: frozenset({"read", "write", "delete"}),
    WRITABLE: frozenset({"read", "write"}),
    READONLY: frozenset({"read"}),
    PRIVATE: frozenset(),
}


def validate_level(level):
    if level not in LEVELS:
        raise ValidationError("Invalid permission. Use one of: full, writable, readonly, private.")
    return level


def _load():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_permission(file_id):
    return _load().get(file_id, DEFAULT_LEVEL)


def set_permission(file_id, level):
    validate_level(level)
    with ResourceLock("permissions", wait_seconds=5.0,
                      busy_message="Permission store is busy. Please retry later."):
        data = _load()
        data[file_id] = level
        write_json_atomic(PERMISSIONS_FILE, data)


def remove_permission(file_id):
    with ResourceLock("permissions", wait_seconds=5.0,
                      busy_message="Permission store is busy. Please retry later."):
        data = _load()
        data.pop(file_id, None)
        write_json_atomic(PERMISSIONS_FILE, data)


def is_allowed(username, owner, file_id, operation):
    """Pure permission evaluation (no logging)."""
    if username == owner:
        return True
    level = get_permission(file_id)
    return operation in ALLOWED_OPERATIONS.get(level, frozenset())


def check_access(username, owner, file_id, operation):
    """Verify access and record the verification in the operation log."""
    level = get_permission(file_id)
    granted = username == owner or operation in ALLOWED_OPERATIONS.get(level, frozenset())
    log_operation(
        username,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if granted else "DENIED",
        f"operation={operation}; permission_level={level}; owner={owner}",
    )
    return granted


def enforce_access(username, owner, file_id, operation):
    if not check_access(username, owner, file_id, operation):
        raise PermissionDenied("Permission denied.")
