"""File access permission model and enforcement.

Levels:
  full      - everyone may read, write and delete.
  writable  - everyone may read and write; only the owner may delete.
  readonly  - everyone may read; only the owner may write or delete.
  private   - only the owner may read, write or delete.
The owner always has full access.
"""
import time

from distributed_fs import config_store, op_log, paths
from distributed_fs.errors import FileSystemError
from distributed_fs.lock import FileLock

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"
LOCK_WAIT_SECONDS = 5.0
METADATA_LOCK_TIMEOUT = 30


def validate_level(level):
    """Raise FileSystemError if the permission level is not recognised."""
    if level not in LEVELS:
        raise FileSystemError(
            "Invalid permission level. Use one of: full, writable, readonly, private.",
            400,
        )


def get_entry(file_id):
    """Return the metadata dictionary for a file identifier, or None."""
    entry = config_store.load_permissions().get(file_id)
    return dict(entry) if isinstance(entry, dict) else None


def get_level(file_id):
    """Return the permission level of a file identifier."""
    entry = get_entry(file_id)
    if entry and entry.get("permission") in LEVELS:
        return entry["permission"]
    return DEFAULT_LEVEL


def is_allowed(user, owner, level, operation):
    """Pure permission rule. operation is READ, WRITE or DELETE."""
    if user == owner:
        return True
    if operation == "READ":
        return level in ("full", "writable", "readonly")
    if operation == "WRITE":
        return level in ("full", "writable")
    if operation == "DELETE":
        return level == "full"
    return False


def enforce(user, owner, file_id, level, operation):
    """Verify permission, log the verification, and raise if denied."""
    allowed = is_allowed(user, owner, level, operation)
    op_log.record(
        user,
        "PERMISSION_CHECK",
        file_id,
        level,
        f"{operation} {'GRANTED' if allowed else 'DENIED'}",
    )
    if not allowed:
        raise FileSystemError("Permission denied.", 403)


def _modify(file_id, action):
    lock = FileLock("permissions", paths.TEMP_DIR, METADATA_LOCK_TIMEOUT)
    if not lock.acquire(wait_seconds=LOCK_WAIT_SECONDS):
        raise FileSystemError("Permission store is busy. Please retry later.", 423)
    try:
        data = config_store.load_permissions()
        action(data)
        config_store.save_permissions(data)
    finally:
        lock.release()


def update_entry(file_id, owner, changes):
    """Create or update metadata for a file identifier."""
    now = op_log.now_text()

    def action(data):
        current = data.get(file_id)
        if isinstance(current, dict):
            entry = dict(current)
        else:
            entry = {"owner": owner, "permission": DEFAULT_LEVEL, "created": now}
        entry.update(changes)
        data[file_id] = entry

    _modify(file_id, action)


def delete_entry(file_id):
    """Remove metadata for a file identifier."""
    _modify(file_id, lambda data: data.pop(file_id, None))
