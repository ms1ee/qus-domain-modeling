"""Access levels and permission rules.

Levels:
  full      (shared)   read, write and delete for everyone
  writable             read and write for everyone, no delete
  readonly             read only for everyone
  private              owner only
The owner of a file always has full access.
"""

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"

LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)

_CREATE_ALIASES = {
    "writable": WRITABLE,
    "readonly": READONLY,
    "private": PRIVATE,
    "shared": FULL,
    "full": FULL,
}

_GRANTS = {
    FULL: frozenset({"read", "write", "delete"}),
    WRITABLE: frozenset({"read", "write"}),
    READONLY: frozenset({"read"}),
    PRIVATE: frozenset(),
}


def normalize_level(text):
    """Map user input to a stored level, or None if invalid."""
    return _CREATE_ALIASES.get((text or "").strip().lower())


def is_allowed(operation, level, is_owner):
    if is_owner:
        return True
    return operation in _GRANTS.get(level, frozenset())
