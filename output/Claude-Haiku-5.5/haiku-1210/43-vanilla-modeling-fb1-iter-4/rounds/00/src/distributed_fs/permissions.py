"""Access permission levels and access-control rules."""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_PERMISSION = "private"


def is_valid_level(level):
    """Return True if level is one of the four supported permission levels."""
    return level in PERMISSION_LEVELS


def is_allowed(operation, requester, owner, level):
    """Decide whether requester may perform operation on a file.

    operation is one of "read", "write", "delete".
    The owner always has full control. Other users are governed by the level:
      - full:     read, write, delete
      - writable: read, write (no delete)
      - readonly: read only
      - private:  no access
    """
    if requester == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
