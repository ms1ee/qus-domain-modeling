"""Access-control rules for the four permission levels."""
from distributed_fs import config


def check_permission(owner, username, level, operation):
    """Return True if ``username`` may perform ``operation`` ('read', 'write', 'delete').

    - The owner always has complete access.
    - full: complete access including deletion.
    - writable: read and write, no deletion.
    - readonly: read only.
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


def permission_of(file_id):
    levels = config.load_json(config.PERMISSIONS_FILE, {})
    level = levels.get(file_id, "private")
    return level if level in config.PERMISSION_LEVELS else "private"
