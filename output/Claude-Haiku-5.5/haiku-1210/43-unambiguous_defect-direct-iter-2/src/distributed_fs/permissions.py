"""Permission levels and access checks.

Levels:
  full      - everyone may read, write and delete.
  writable  - everyone may read and write; only the owner may delete.
  readonly  - everyone may read; only the owner may write or delete.
  private   - only the owner may read, write or delete.
The owner always has full rights on their own files.
"""

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import PERMISSIONS_FILE

VALID_PERMISSIONS = ("full", "writable", "readonly", "private")


def allowed(level, operation, is_owner):
    """Return True if an operation ("read", "write", "delete") is permitted."""
    if is_owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def load_permissions():
    data = read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(permissions):
    write_json(PERMISSIONS_FILE, permissions)
