"""Access rules for the four permission levels."""

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"


def is_allowed(level, operation, is_owner):
    """Return True if a user may perform operation on a file with the given level.

    - full:     read, write and delete for everyone.
    - writable: read and write for everyone; no deletion.
    - readonly: read only.
    - private:  everything, but only for the file owner.
    """
    if level == "full":
        return True
    if level == "writable":
        return operation in (OP_READ, OP_WRITE)
    if level == "readonly":
        return operation == OP_READ
    if level == "private":
        return bool(is_owner)
    return False
