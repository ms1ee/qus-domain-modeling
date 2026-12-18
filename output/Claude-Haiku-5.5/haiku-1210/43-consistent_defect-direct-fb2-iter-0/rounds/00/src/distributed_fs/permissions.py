"""Access control rules for the four file access modes.

Levels:
  full      (shared)   read, write and delete by everyone
  writable             read and write by everyone, no delete
  readonly             read by everyone
  private              owner only
The owner always has complete access.
"""

from distributed_fs.logger import log_event

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

_OPERATION_LEVELS = {
    "read": {"full", "writable", "readonly"},
    "write": {"full", "writable"},
    "delete": {"full"},
}


def normalize_permission(value):
    """Return the canonical permission level, or None if invalid."""
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().lower())


def can_access(username, owner, level, operation):
    """Return True if the user may perform operation on the file (no logging)."""
    if username == owner:
        return True
    return level in _OPERATION_LEVELS.get(operation, set())


def check_permission(username, owner, file_id, level, operation):
    """Verify permission and record the verification in the operation log."""
    allowed = can_access(username, owner, level, operation)
    log_event(
        username,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation}; permission={level}",
    )
    return allowed
