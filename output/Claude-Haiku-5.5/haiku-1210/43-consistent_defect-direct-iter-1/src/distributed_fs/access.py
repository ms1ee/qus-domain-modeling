"""Permission levels, permission storage and access checks."""
from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.logger import log_operation
from distributed_fs.paths import PERMISSIONS_FILE

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

# Levels that grant non-owner users each action.
_ACTION_LEVELS = {
    "read": ("full", "writable", "readonly"),
    "write": ("full", "writable"),
    "delete": ("full",),
}


def normalize_level(value):
    """Return the canonical permission level, or None if invalid."""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def _load():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def _update(action):
    lock = FileLock("permissions", timeout=60.0)
    if not lock.acquire():
        raise FSError("Permission store is busy. Please retry later.")
    try:
        data = _load()
        action(data)
        write_json(PERMISSIONS_FILE, data)
    finally:
        lock.release()


def get_permission(file_id):
    """Return the permission level stored for a file identifier."""
    level = _load().get(file_id, DEFAULT_LEVEL)
    return level if level in LEVELS else DEFAULT_LEVEL


def set_permission(file_id, level):
    """Store the permission level for a file identifier."""

    def _set(data):
        data[file_id] = level

    _update(_set)


def remove_permission(file_id):
    """Remove the permission entry for a file identifier."""

    def _remove(data):
        data.pop(file_id, None)

    _update(_remove)


def can_access(user, owner, file_id, action):
    """Return True if user may perform action on file_id, without logging."""
    if user == owner:
        return True
    return get_permission(file_id) in _ACTION_LEVELS[action]


def check_access(user, owner, file_id, action, operation):
    """Verify access and record the verification in the operation log."""
    level = get_permission(file_id)
    granted = can_access(user, owner, file_id, action)
    log_operation(
        user,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if granted else "DENIED",
        permission=level,
        detail=f"operation={operation}",
    )
    return granted
