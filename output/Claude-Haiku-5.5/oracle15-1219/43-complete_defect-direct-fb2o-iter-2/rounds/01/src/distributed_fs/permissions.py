"""Access-control rules for the four permission levels.

- full:     everyone may read, write and delete.
- writable: everyone may read and write; only the owner may delete.
- readonly: everyone may read; only the owner may write or delete.
- private:  only the owner may access the file.
The owner always has full access.
"""

OP_READ = "read"
OP_WRITE = "write"
OP_DELETE = "delete"


def is_allowed(level, is_owner, operation):
    """Return True when the given operation is permitted."""
    if is_owner or level == "full":
        return True
    if level == "writable":
        return operation in (OP_READ, OP_WRITE)
    if level == "readonly":
        return operation == OP_READ
    return False
