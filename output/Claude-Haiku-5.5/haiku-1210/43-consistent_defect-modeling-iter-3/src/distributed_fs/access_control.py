"""File permission levels and access rules.

Levels:
  full      (shared)  - complete access, including deletion, for everyone.
  writable            - read and write for everyone, no deletion by non-owners.
  readonly            - read for everyone; only the owner may modify or delete.
  private             - only the owner may access the file.
The owner of a file always has complete access.
"""

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"

DEFAULT_PERMISSION = PRIVATE

_ALIASES = {
    "full": FULL,
    "shared": FULL,
    "writable": WRITABLE,
    "readonly": READONLY,
    "private": PRIVATE,
}


def normalize_permission(value):
    """Return the canonical permission level, or None if the value is unknown."""
    if value is None:
        return None
    return _ALIASES.get(str(value).strip().lower())


def is_operation_allowed(level, is_owner, operation):
    """Decide whether a user may perform operation ('create', 'read', 'write', 'delete')."""
    if operation == "create":
        return True
    if is_owner:
        return True
    if level == FULL:
        return True
    if level == WRITABLE:
        return operation in ("read", "write")
    if level == READONLY:
        return operation == "read"
    return False
