"""Permission levels, access checks and the permission table.

Permission levels:
  full      - anyone may read, write and delete
  writable  - anyone may read and write, nobody may delete
  readonly  - anyone may read only
  private   - only the owner may read, write and delete
"""
from distributed_fs.common import load_json, save_json
from distributed_fs.config import VALID_PERMISSIONS
from distributed_fs.errors import DFSError
from distributed_fs.locking import FileLock
from distributed_fs.logger import OperationLogger
from distributed_fs.paths import PERMISSIONS_FILE

DEFAULT_LEVEL = "private"
TABLE_LOCK = "permission-table"


def allowed(level, operation, is_owner):
    """Pure decision function: may a user perform operation on a file?"""
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    if level == "private":
        return bool(is_owner)
    return False


def _load_table():
    table = load_json(PERMISSIONS_FILE, {})
    return table if isinstance(table, dict) else {}


def get_level(file_id):
    """Return the stored permission level of a file, or None."""
    return _load_table().get(file_id)


def set_level(file_id, level):
    """Store the permission level of a file."""
    if level not in VALID_PERMISSIONS:
        raise DFSError("Invalid permission. Use full, writable, readonly or private.")
    lock = FileLock(TABLE_LOCK, 30)
    if not lock.acquire(wait_seconds=5.0):
        raise DFSError("System busy, retry later.")
    try:
        table = _load_table()
        table[file_id] = level
        save_json(PERMISSIONS_FILE, table)
    finally:
        lock.release()


def remove_level(file_id):
    """Remove the permission entry of a file."""
    lock = FileLock(TABLE_LOCK, 30)
    if not lock.acquire(wait_seconds=5.0):
        raise DFSError("System busy, retry later.")
    try:
        table = _load_table()
        table.pop(file_id, None)
        save_json(PERMISSIONS_FILE, table)
    finally:
        lock.release()


def check(username, owner, file_id, operation):
    """Verify permission for an operation and record the verification in the log."""
    level = get_level(file_id) or DEFAULT_LEVEL
    granted = allowed(level, operation, username == owner)
    OperationLogger.log(
        username,
        f"PERMISSION_CHECK({operation})",
        file_id,
        "GRANTED" if granted else "DENIED",
        level,
        "PASSED" if granted else "FAILED",
    )
    return granted
