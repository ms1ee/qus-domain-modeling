"""Access permission levels and rules."""

LEVELS = ("full", "writable", "readonly", "private")
OPERATIONS = ("read", "write", "delete")


def is_valid_level(level):
    return level in LEVELS


def is_allowed(level, operation, is_owner):
    """Decide whether an operation is allowed under a permission level.

    full:     read, write and delete for everyone.
    writable: read and write for everyone, no deletion.
    readonly: reading only for everyone.
    private:  only the owner may access (read, write, delete).
    """
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    if level == "private":
        return bool(is_owner)
    return False
