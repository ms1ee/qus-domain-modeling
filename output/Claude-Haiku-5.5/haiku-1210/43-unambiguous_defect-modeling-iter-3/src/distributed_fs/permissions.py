"""Access permission levels and checks.

Levels:
  full     - owner, read, write and delete by everyone
  writable - read and write by everyone, no deletion by others
  readonly - read only for everyone except the owner
  private  - only the owner
The owner always has full access.
"""
from distributed_fs import config, oplog
from distributed_fs.errors import InvalidArgument
from distributed_fs.lock import acquire_lock

LEVELS = ("full", "writable", "readonly", "private")


def validate_level(level):
    if level not in LEVELS:
        raise InvalidArgument("Invalid permission. Use one of: full, writable, readonly, private.")


def _table():
    data = config.read_json(config.PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_level(file_identifier):
    level = _table().get(file_identifier)
    return level if level in LEVELS else None


def set_level(file_identifier, level):
    validate_level(level)
    with acquire_lock("permissions", 30, wait_seconds=30,
                      busy_message="Permission store is busy, please retry later."):
        table = _table()
        table[file_identifier] = level
        config.write_json_atomic(config.PERMISSIONS_FILE, table)


def remove_level(file_identifier):
    with acquire_lock("permissions", 30, wait_seconds=30,
                      busy_message="Permission store is busy, please retry later."):
        table = _table()
        if file_identifier in table:
            del table[file_identifier]
            config.write_json_atomic(config.PERMISSIONS_FILE, table)


def is_allowed(user_id, owner, level, operation):
    """Pure access decision (no logging)."""
    if user_id == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False  # private or unknown


def verify(user_id, operation, file_identifier, owner, level):
    """Check access and record the verification in the operation log."""
    allowed = is_allowed(user_id, owner, level, operation)
    oplog.log_operation(
        user_id,
        f"PERMISSION_CHECK({operation})",
        file_identifier,
        level,
        "GRANTED" if allowed else "DENIED",
    )
    return allowed
