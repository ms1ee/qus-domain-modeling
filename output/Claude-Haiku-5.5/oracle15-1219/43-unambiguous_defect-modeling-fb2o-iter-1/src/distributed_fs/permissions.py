"""Permission levels and access control rules."""
import os

from distributed_fs.config import PERMISSION_LEVELS, load_permissions, save_permissions
from distributed_fs.locks import exclusive

DEFAULT_LEVEL = "private"

# Levels (for non-owners) that allow each operation.
OPERATION_RULES = {
    "READ_FILE": ("full", "writable", "readonly"),
    "WRITE_FILE": ("full", "writable"),
    "DELETE_FILE": ("full",),
}


def get_level(file_id):
    """Return the permission level stored for a file identifier."""
    level = load_permissions().get(file_id)
    return level if level in PERMISSION_LEVELS else DEFAULT_LEVEL


def is_allowed(username, owner, file_id, operation):
    """Return (allowed, level). The owner always has access."""
    level = get_level(file_id)
    if username == owner:
        return True, level
    return level in OPERATION_RULES.get(operation, ()), level


def set_level(file_id, level):
    """Store the permission level for a file identifier."""
    with exclusive("permissions", f"pid-{os.getpid()}", 30.0, 30.0):
        data = load_permissions()
        data[file_id] = level
        save_permissions(data)


def remove_level(file_id):
    """Remove the permission entry of a file."""
    with exclusive("permissions", f"pid-{os.getpid()}", 30.0, 30.0):
        data = load_permissions()
        data.pop(file_id, None)
        save_permissions(data)
