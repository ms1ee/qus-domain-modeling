"""Access control rules for the four permission levels."""

READ_OPERATION = "read"
WRITE_OPERATION = "write"
DELETE_OPERATION = "delete"


def is_allowed(username, owner, level, operation):
    """Return True when username may perform operation on a file.

    - The owner always has full access.
    - full:     other users may read, write and delete.
    - writable: other users may read and write, but not delete.
    - readonly: other users may only read.
    - private:  only the owner may access the file.
    """
    if username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in (READ_OPERATION, WRITE_OPERATION)
    if level == "readonly":
        return operation == READ_OPERATION
    return False
