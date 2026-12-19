"""Access control for the four permission levels.

Levels:
  full      - everyone may read, write and delete
  writable  - everyone may read and write; only the owner may delete
  readonly  - everyone may read; nobody may write; only the owner may delete
  private   - only the owner may read, write and delete
"""

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"
LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)
ACTIONS = ("read", "write", "delete")

_ALL = "all"
_OWNER = "owner"
_NONE = "none"

_RULES = {
    FULL: {"read": _ALL, "write": _ALL, "delete": _ALL},
    WRITABLE: {"read": _ALL, "write": _ALL, "delete": _OWNER},
    READONLY: {"read": _ALL, "write": _NONE, "delete": _OWNER},
    PRIVATE: {"read": _OWNER, "write": _OWNER, "delete": _OWNER},
}


def is_allowed(level, owner, user, action):
    """Pure permission decision used for checks and listing filters."""
    rule = _RULES.get(level, {}).get(action, _NONE)
    if rule == _ALL:
        return True
    if rule == _OWNER:
        return user == owner
    return False


def check_permission(logger, user, action, file_id, owner, level):
    """Evaluate permission and record the verification in the operation log."""
    granted = is_allowed(level, owner, user, action)
    logger.log(
        user,
        "PERMISSION_CHECK",
        file_id,
        "GRANTED" if granted else "DENIED",
        permission_level=level,
        details=f"action={action}",
    )
    return granted
