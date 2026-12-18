"""File access modes and permission checks.

Levels:
  full      - owner: everything; others: read, write, delete
  writable  - owner: everything; others: read, write (no deletion)
  readonly  - owner: everything; others: read only
  private   - owner only
"""
import os

from distributed_fs.config_store import load_permissions, save_permissions
from distributed_fs.errors import FSError
from distributed_fs.locks import FileLock
from distributed_fs.logger import log_operation
from distributed_fs.paths import TEMP_DIR

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"

RULES = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},
    "readonly": {"read"},
    "private": set(),
}


def normalize_level(level):
    """Validate a permission level name and return it in lower case."""
    value = str(level).lower()
    if value not in LEVELS:
        raise FSError("Invalid permission level. Use one of: full, writable, readonly, private.")
    return value


def get_level(file_id):
    """Return the permission level stored for a file identifier."""
    level = load_permissions().get(file_id, DEFAULT_LEVEL)
    return level if level in LEVELS else DEFAULT_LEVEL


def _store_lock():
    return FileLock(
        os.path.join(TEMP_DIR, "permissions.lock"),
        stale_after=30.0,
        wait=5.0,
        busy_message="Permission store is busy, please retry later.",
    )


def set_level(file_id, level):
    level = normalize_level(level)
    with _store_lock():
        data = load_permissions()
        data[file_id] = level
        save_permissions(data)


def remove_level(file_id):
    with _store_lock():
        data = load_permissions()
        data.pop(file_id, None)
        save_permissions(data)


def is_allowed(username, owner, file_id, operation):
    """Pure decision function: returns True if the operation is permitted."""
    if username == owner:
        return True
    level = get_level(file_id)
    return operation in RULES.get(level, set())


def check_access(username, owner, file_id, operation):
    """Verify access and record the verification in the operation log."""
    level = get_level(file_id)
    granted = is_allowed(username, owner, file_id, operation)
    log_operation(
        username,
        "PERMISSION_" + operation.upper(),
        file_id,
        "GRANTED" if granted else "DENIED",
        "permission=%s owner=%s" % (level, owner),
    )
    return granted
