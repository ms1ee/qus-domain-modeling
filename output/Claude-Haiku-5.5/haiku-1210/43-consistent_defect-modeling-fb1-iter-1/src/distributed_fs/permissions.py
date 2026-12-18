"""Access control: permission levels, permission checks, and permission records.

Levels:
  full      - read, write, delete (shared access)
  writable  - read, write
  readonly  - read only
  private   - owner only
The owner of a file always has full access.
"""
from distributed_fs.errors import FSError
from distributed_fs.fileio import read_json, update_json
from distributed_fs.oplog import log_operation
from distributed_fs.paths import PERMISSIONS_FILE

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)

_INPUT_ALIASES = {
    "writable": WRITABLE,
    "readonly": READONLY,
    "read-only": READONLY,
    "private": PRIVATE,
    "shared": FULL,
    "full": FULL,
}

_GRANTS = {
    FULL: {"read", "write", "delete"},
    WRITABLE: {"read", "write"},
    READONLY: {"read"},
    PRIVATE: set(),
}


def normalize_level(text):
    """Convert user input into a permission level or raise FSError."""
    key = (text or "").strip().lower()
    if key not in _INPUT_ALIASES:
        raise FSError("Invalid permission. Use writable, readonly, or private.")
    return _INPUT_ALIASES[key]


def load_levels():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(file_id):
    """Permission level of a file; unknown files are private."""
    return load_levels().get(file_id, PRIVATE)


def set_level(file_id, level):
    def mutate(data):
        data[file_id] = level

    update_json(PERMISSIONS_FILE, "permissions", {}, mutate)


def remove_level(file_id):
    def mutate(data):
        data.pop(file_id, None)

    update_json(PERMISSIONS_FILE, "permissions", {}, mutate)


def reset_levels():
    def mutate(data):
        data.clear()

    update_json(PERMISSIONS_FILE, "permissions", {}, mutate)


def is_allowed(user_id, owner, level, operation):
    """Return True if user_id may perform operation on a file."""
    if user_id == owner:
        return True
    return operation in _GRANTS.get(level, set())


def check_access(user_id, owner, file_id, level, operation):
    """Verify access, log the verification, and raise FSError when denied."""
    granted = is_allowed(user_id, owner, level, operation)
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if granted else "DENIED",
        f"operation={operation}; permission={level}",
    )
    if not granted:
        raise FSError("Permission denied.")
