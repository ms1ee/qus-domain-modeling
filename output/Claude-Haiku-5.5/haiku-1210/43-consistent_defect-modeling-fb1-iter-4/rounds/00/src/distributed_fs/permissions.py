"""Access control: permission levels and verification with logging.

Levels:
  full      - shared access: read, write and delete
  writable  - read and write, no delete
  readonly  - read only
  private   - owner only
The owner of a file always has full control.
"""
from distributed_fs import oplog

LEVELS = ("full", "writable", "readonly", "private")

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "read-only": "readonly",
    "private": "private",
}


def normalize_level(value):
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def is_allowed(level, operation, user, owner):
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False


def check_access(user, owner, file_name, level, operation):
    """Verify access and record the verification in the operation log."""
    allowed = is_allowed(level, operation, user, owner)
    oplog.log_operation(
        user,
        "PERMISSION_CHECK",
        f"{file_name} ({operation})",
        level,
        "GRANTED" if allowed else "DENIED",
    )
    return allowed
