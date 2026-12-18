"""Access permission levels and access rules."""

LEVELS = ("full", "writable", "readonly", "private")


def is_valid_level(level):
    return level in LEVELS


def is_allowed(owner_id, user_id, level, operation):
    """Return True if user_id may perform operation (read, write, delete) on a file."""
    if user_id == owner_id:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
