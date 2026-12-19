"""Access-control rules for the four permission levels."""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"


def is_allowed(username, owner, level, operation):
    """Decide whether username may perform operation ('read', 'write', 'delete').

    - The owner always has full access.
    - full: any user may read, write and delete.
    - writable: any user may read and write, but not delete.
    - readonly: any user may read only.
    - private: only the owner.
    """
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
