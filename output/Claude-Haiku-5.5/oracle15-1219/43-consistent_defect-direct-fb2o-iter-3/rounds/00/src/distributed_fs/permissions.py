"""File access modes and permission verification."""

from distributed_fs import config, logger
from distributed_fs.errors import FSError
from distributed_fs.filelock import locked
from distributed_fs import paths

LEVELS = ("full", "writable", "readonly", "private")
DEFAULT_LEVEL = "private"

# Operations permitted to non-owners for each permission level.
#   full     : read, write, delete
#   writable : read, write (no delete)
#   readonly : read only
#   private  : owner only
ALLOWED = {
    "read": {"full", "writable", "readonly"},
    "write": {"full", "writable"},
    "delete": {"full"},
}


def file_key(owner, name):
    """Unique file identifier in the form {owner_id}_{file_name}."""
    return f"{owner}_{name}"


def get_level(key):
    return config.load_permissions().get(key, DEFAULT_LEVEL)


def is_granted(username, owner, level, operation):
    if username == owner:
        return True
    return level in ALLOWED.get(operation, set())


def verify(username, owner, name, operation, level=None):
    """Verify an operation; log the check and raise FSError when denied."""
    key = file_key(owner, name)
    if level is None:
        level = get_level(key)
    granted = is_granted(username, owner, level, operation)
    logger.log_permission(username, operation, key, level, granted)
    if not granted:
        raise FSError("Permission denied.")
    return level


def set_level(key, level):
    with locked(paths.PERMISSIONS_LOCK):
        data = config.load_permissions()
        data[key] = level
        config.save_permissions(data)


def remove_level(key):
    with locked(paths.PERMISSIONS_LOCK):
        data = config.load_permissions()
        data.pop(key, None)
        config.save_permissions(data)
