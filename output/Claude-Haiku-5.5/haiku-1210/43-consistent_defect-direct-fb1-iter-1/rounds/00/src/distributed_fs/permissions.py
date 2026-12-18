"""Access level definitions and verification rules."""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_ALIASES = {"shared": "full"}


def normalize_level(value):
    """Return the canonical permission level, or None if invalid."""
    if not isinstance(value, str):
        return None
    level = value.strip().lower()
    level = _ALIASES.get(level, level)
    return level if level in PERMISSION_LEVELS else None


def check_access(operation, level, is_owner):
    """Return True if a user may perform operation ('read', 'write', 'delete')."""
    if is_owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False  # private: owner only
