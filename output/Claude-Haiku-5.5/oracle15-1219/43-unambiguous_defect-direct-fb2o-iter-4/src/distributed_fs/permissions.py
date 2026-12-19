"""Permission levels and access checks.

Levels:
  full     - owner and all other users may read, write and delete.
  writable - owner and all other users may read and write; only owner may delete.
  readonly - everyone may read; only the owner may write or delete.
  private  - only the owner may access.
The owner always has full access.
"""
from distributed_fs import config
from distributed_fs.logger import log_operation


def load_permissions():
    """Return the permission table {file_id: level}."""
    data = config.read_json(config.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(perms, file_id):
    """Return the permission level of a file (private when unknown)."""
    return perms.get(file_id, "private")


def is_allowed(user, owner, level, op):
    """Pure permission decision for operation op ('read', 'write' or 'delete')."""
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return op in ("read", "write")
    if level == "readonly":
        return op == "read"
    return False


def check_access(user, file_id, owner, level, op):
    """Verify access and record the verification in the operation log."""
    allowed = is_allowed(user, owner, level, op)
    log_operation(user, "PERMISSION_CHECK", file_id,
                  "GRANTED" if allowed else "DENIED",
                  f"operation={op} level={level}")
    return allowed
