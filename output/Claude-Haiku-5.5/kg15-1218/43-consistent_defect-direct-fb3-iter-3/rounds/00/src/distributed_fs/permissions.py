"""Permission levels and access rules.

Levels:
  full      (shared)   - read, write and delete by anyone
  writable             - read and write by anyone, delete only by owner
  readonly             - read by anyone, write and delete only by owner
  private              - read, write and delete only by owner
The owner always has full access.
"""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_ALIASES = {
    "shared": "full",
    "full": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

_RULES = {
    "read": ("full", "writable", "readonly"),
    "write": ("full", "writable"),
    "delete": ("full",),
}


def normalize_permission(value):
    """Map user input to a permission level, or None if invalid."""
    if value is None:
        return None
    return _ALIASES.get(str(value).strip().lower())


def is_allowed(user, owner, level, operation):
    """Return True if ``user`` may perform ``operation`` on a file."""
    if user == owner:
        return True
    allowed_levels = _RULES.get(operation)
    if allowed_levels is None:
        return False
    return level in allowed_levels
