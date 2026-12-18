"""Access control rules for the four permission levels."""

FULL = "full"
WRITABLE = "writable"
READONLY = "readonly"
PRIVATE = "private"

LEVELS = (FULL, WRITABLE, READONLY, PRIVATE)

# Levels that grant a given operation to users who are not the owner.
_GRANTS = {
    "read": {FULL, WRITABLE, READONLY},
    "write": {FULL, WRITABLE},
    "delete": {FULL},
}


def check_access(username, owner, level, operation):
    """Return True if username may perform operation on a file with the given owner and level.

    The owner always has access. Other users are granted access only by the
    file's permission level; private files are accessible only to the owner.
    """
    if operation not in _GRANTS:
        return False
    if username == owner:
        return True
    return level in _GRANTS[operation]
