"""Access control rules for the four permission levels."""

from distributed_fs.settings import PERMISSION_LEVELS


def check_access(username, owner, level, operation):
    """Return True if `username` may perform `operation` ('read', 'write', 'delete').

    - The owner always has full access.
    - private: only the owner.
    - full: read, write and delete.
    - writable: read and write, but not delete.
    - readonly: read only.
    """
    if username is None:
        return False
    if username == owner:
        return True
    if level not in PERMISSION_LEVELS:
        return False
    if level == "private":
        return False
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
