"""Permission levels, access rules and permission storage (config/permissions.json).

Rules:
  private  : only the file owner may read, write and delete.
  readonly : everyone may read; nobody may write or delete.
  writable : everyone may read and write; nobody may delete.
  full     : everyone may read, write and delete.
"""
from distributed_fs.jsonstore import read_json, write_json_atomic
from distributed_fs.paths import PERMISSIONS_FILE

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
PERMISSION_LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)
OPERATIONS = ("read", "write", "delete")


def is_allowed(operation, level, is_owner):
    """Return True when a user may perform operation on a file with level."""
    if operation not in OPERATIONS:
        return False
    if level == PRIVATE:
        return bool(is_owner)
    if operation == "read":
        return True
    if operation == "write":
        return level in (FULL, WRITABLE)
    if operation == "delete":
        return level == FULL
    return False


def load_levels():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_levels(levels):
    write_json_atomic(PERMISSIONS_FILE, levels)
