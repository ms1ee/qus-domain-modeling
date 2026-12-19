"""Permission levels and access control.

Levels:
  full      - owner, plus any user may read, write and delete
  writable  - owner, plus any user may read and write (no delete)
  readonly  - owner, plus any user may read only
  private   - only the owner
The owner always has every operation.
"""
from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json
from distributed_fs.locking import update_json_locked
from distributed_fs.logger import log_operation
from distributed_fs.paths import PERMISSIONS_FILE

LEVELS = ("full", "writable", "readonly", "private")

OPERATION_RULES = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}

PERMISSION_RESOURCE = "permissions_lock"


def get_permission(file_id):
    """Permission level of a file (defaults to private when unknown)."""
    return read_json(PERMISSIONS_FILE, {}).get(file_id, "private")


def set_permission(file_id, level):
    if level not in LEVELS:
        raise FSError("Invalid permission. Use full, writable, readonly or private.")

    def mutate(data):
        data[file_id] = level

    update_json_locked(PERMISSION_RESOURCE, PERMISSIONS_FILE, {}, mutate)


def remove_permission(file_id):
    def mutate(data):
        data.pop(file_id, None)

    update_json_locked(PERMISSION_RESOURCE, PERMISSIONS_FILE, {}, mutate)


def is_allowed(username, owner, level, operation):
    """Pure permission decision (no logging)."""
    if username == owner:
        return True
    return operation in OPERATION_RULES.get(level, set())


def check_access(username, owner, file_id, level, operation):
    """Verify access, log the verification, and raise on denial."""
    allowed = is_allowed(username, owner, level, operation)
    log_operation(
        username,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation} permission={level}",
    )
    if not allowed:
        raise FSError("Permission denied.")
