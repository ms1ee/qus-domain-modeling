"""Permission levels and access control rules.

Levels:
  full      - everyone may read, write and delete
  writable  - everyone may read and write, nobody else may delete
  readonly  - everyone may read only
  private   - only the owner may access

The owner of a file always has full access to it.
"""
from distributed_fs import config_manager as cm
from distributed_fs import oplog
from distributed_fs.paths import PERMISSIONS_FILE

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"


def load_permissions():
    data = cm.read_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def save_permissions(permissions):
    cm.write_json(PERMISSIONS_FILE, permissions)


def get_level(permissions, file_id):
    return permissions.get(file_id, DEFAULT_LEVEL)


def is_allowed(user, owner, level, operation):
    """operation is one of 'read', 'write', 'delete'."""
    if user == owner:
        return True
    if level == "full":
        return operation in ("read", "write", "delete")
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def verify(user, owner, file_id, level, operation):
    """Check access and record the verification in the operation log."""
    allowed = is_allowed(user, owner, level, operation)
    oplog.record(
        user,
        "PERMISSION_CHECK",
        file_id,
        "ALLOWED" if allowed else "DENIED",
        f"operation={operation} permission={level}",
    )
    return allowed
