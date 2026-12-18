"""Permission levels and access rules.

full      - owner and every user may read, write and delete.
writable  - owner and every user may read and write, but not delete.
readonly  - owner may do everything; other users may read only.
private   - only the file owner may access the file.
"""

LEVELS = ("full", "writable", "readonly", "private")
OPERATIONS = ("read", "write", "delete")


def is_allowed(level, is_owner, operation):
    """Return True if a user with the given relation to the file may perform operation."""
    if is_owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False
