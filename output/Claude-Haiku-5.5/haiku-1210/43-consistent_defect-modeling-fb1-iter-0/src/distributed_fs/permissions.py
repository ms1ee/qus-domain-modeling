"""Permission levels and access rules.

Levels:
  shared   - everyone may read, write and delete
  writable - everyone may read and write, only the owner may delete
  readonly - everyone may only read (nobody may write or delete)
  private  - only the owner may access
The owner always has full access except when the level is readonly.
"""

SHARED = "shared"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
LEVELS = (SHARED, WRITABLE, READONLY, PRIVATE)

READ = "read"
WRITE = "write"
DELETE = "delete"

_ALIASES = {"full": SHARED}


def normalize_level(value):
    """Return the canonical permission level, or None when invalid."""
    if not isinstance(value, str):
        return None
    level = value.strip().lower()
    level = _ALIASES.get(level, level)
    return level if level in LEVELS else None


def is_allowed(level, owner, user, operation):
    """Return True when user may perform operation (read/write/delete) on a file."""
    if level == READONLY:
        return operation == READ
    if user == owner:
        return True
    if level == SHARED:
        return True
    if level == WRITABLE:
        return operation in (READ, WRITE)
    return False
