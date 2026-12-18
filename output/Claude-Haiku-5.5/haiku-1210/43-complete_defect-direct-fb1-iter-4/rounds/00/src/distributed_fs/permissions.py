"""Access permission levels and verification rules.

Levels:
  full      - everyone may read, write and delete.
  writable  - everyone may read and write; nobody may delete.
  readonly  - everyone may read; only the owner may write; nobody else may write or delete.
  private   - only the owner may read, write or delete.
"""

from distributed_fs.errors import FSError
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import PERMISSIONS_FILE

PERM_FULL = "full"
PERM_WRITABLE = "writable"
PERM_READONLY = "readonly"
PERM_PRIVATE = "private"
PERMISSION_LEVELS = (PERM_FULL, PERM_WRITABLE, PERM_READONLY, PERM_PRIVATE)

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"


def normalize_level(level):
    value = str(level).strip().lower()
    if value not in PERMISSION_LEVELS:
        raise FSError("Invalid permission. Use one of: full, writable, readonly, private.")
    return value


def is_allowed(level, operation, user, owner):
    """Return True when ``user`` may perform ``operation`` on a file owned by ``owner``."""
    if level == PERM_FULL:
        return True
    is_owner = user == owner
    if level == PERM_WRITABLE:
        return operation in (OP_READ, OP_WRITE)
    if level == PERM_READONLY:
        if operation == OP_READ:
            return True
        if operation == OP_WRITE:
            return is_owner
        return False
    if level == PERM_PRIVATE:
        return is_owner
    return False


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(permissions):
    write_json(PERMISSIONS_FILE, permissions)


def get_level(permissions, file_id):
    """Permission level of a file; private when no record exists."""
    return permissions.get(file_id, PERM_PRIVATE)
