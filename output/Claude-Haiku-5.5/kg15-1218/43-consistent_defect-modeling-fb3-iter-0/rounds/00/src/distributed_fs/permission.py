"""Permission levels and access checks.

Levels:
  full      (shared)   - everyone may read, write and delete
  writable             - everyone may read and write, not delete
  readonly             - everyone may read only
  private              - only the owner may access
The owner always has full access.
"""
from distributed_fs.fileutil import read_json, write_json_atomic
from distributed_fs.paths import PERMISSIONS_FILE

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"

PERMISSION_LEVELS = (WRITABLE, READONLY, PRIVATE, FULL)

_ALIASES = {
    "full": FULL,
    "shared": FULL,
    "writable": WRITABLE,
    "readonly": READONLY,
    "read-only": READONLY,
    "private": PRIVATE,
}

_ALLOWED = {
    FULL: frozenset({"read", "write", "delete"}),
    WRITABLE: frozenset({"read", "write"}),
    READONLY: frozenset({"read"}),
    PRIVATE: frozenset(),
}


def normalize_level(value):
    """Return the canonical permission level or None if invalid."""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def _load():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(file_id):
    """Return the permission level of a file (private when unknown)."""
    return _load().get(file_id, PRIVATE)


def set_level(file_id, level):
    data = _load()
    data[file_id] = level
    write_json_atomic(PERMISSIONS_FILE, data)


def remove(file_id):
    data = _load()
    if file_id in data:
        del data[file_id]
        write_json_atomic(PERMISSIONS_FILE, data)


def clear_all():
    write_json_atomic(PERMISSIONS_FILE, {})


def is_allowed(owner, user, level, action):
    """Check whether user may perform action ('read', 'write', 'delete')."""
    if user == owner:
        return True
    return action in _ALLOWED.get(level, frozenset())
