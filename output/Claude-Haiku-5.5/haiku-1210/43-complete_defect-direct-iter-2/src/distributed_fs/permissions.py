"""Access-control rules for the four permission levels."""

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

PERMISSION_DESCRIPTIONS = {
    "full": "everyone may read, write and delete",
    "writable": "everyone may read and write; only the owner may delete",
    "readonly": "everyone may read; only the owner may write or delete",
    "private": "only the owner may access the file",
}


def check_permission(user, owner, level, operation):
    """Return True if ``user`` may perform ``operation`` ('read', 'write', 'delete')."""
    if user == owner:
        return True
    if level not in PERMISSION_LEVELS:
        level = "private"
    if operation == "read":
        return level in ("full", "writable", "readonly")
    if operation == "write":
        return level in ("full", "writable")
    if operation == "delete":
        return level == "full"
    return False
