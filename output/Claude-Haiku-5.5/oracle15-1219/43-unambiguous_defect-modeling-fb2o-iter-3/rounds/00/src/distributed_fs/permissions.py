"""Permission levels and access control checks (config/permissions.json).

Levels:
  full      - read, write and delete for everyone
  writable  - read and write for everyone, no deletion
  readonly  - read only for everyone
  private   - owner only (all operations)
"""

from distributed_fs.common import (
    DEFAULT_PERMISSION, PERMISSION_LEVELS, PERMISSIONS_FILE, FSError, read_json, write_json,
)
from distributed_fs.locking import ResourceLock
from distributed_fs.oplog import log_operation

LOCK_TIMEOUT = 30


def validate_level(level):
    if level not in PERMISSION_LEVELS:
        raise FSError("Invalid permission. Use one of: " + ", ".join(PERMISSION_LEVELS) + ".")


def _load():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def _update(mutator):
    lock = ResourceLock("permissions", owner="permissions", timeout=LOCK_TIMEOUT)
    if not lock.acquire(wait=10):
        raise FSError("System busy, please retry later.")
    try:
        data = _load()
        mutator(data)
        write_json(PERMISSIONS_FILE, data)
    finally:
        lock.release()


def get_level(file_id):
    return _load().get(file_id, DEFAULT_PERMISSION)


def set_level(file_id, level):
    validate_level(level)
    _update(lambda data: data.__setitem__(file_id, level))


def remove_level(file_id):
    _update(lambda data: data.pop(file_id, None))


def is_allowed(level, is_owner, operation):
    if level == "private":
        return is_owner
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def evaluate(user, owner, file_id, operation):
    """Return (allowed, level) without logging."""
    level = get_level(file_id)
    return is_allowed(level, user == owner, operation), level


def check_access(user, owner, file_id, operation):
    """Verify access, log the verification and raise when denied."""
    allowed, level = evaluate(user, owner, file_id, operation)
    log_operation(user, "PERMISSION_CHECK", file_id,
                  "GRANTED" if allowed else "DENIED",
                  operation=operation, permission=level)
    if not allowed:
        raise FSError("Permission denied.")
    return level
