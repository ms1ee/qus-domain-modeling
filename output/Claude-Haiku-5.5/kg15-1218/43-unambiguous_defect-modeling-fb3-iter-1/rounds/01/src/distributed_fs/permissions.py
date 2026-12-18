"""Access control rules for the four permission levels."""


def is_allowed(username, owner, level, operation):
    """Decide whether username may perform operation on a file.

    operation is one of "read", "write", "delete".
    - The owner always has full control of the file.
    - private: only the owner.
    - readonly: others may read only.
    - writable: others may read and write, but not delete.
    - full: others may read, write and delete.
    """
    if username == owner:
        return True
    if level == "private":
        return False
    if operation == "read":
        return level in ("full", "writable", "readonly")
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False
