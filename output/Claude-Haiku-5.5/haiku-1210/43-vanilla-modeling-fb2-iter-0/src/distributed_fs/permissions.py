"""Permission levels and access verification."""

from distributed_fs.config import load_permissions, update_permissions
from distributed_fs.errors import PermissionDenied
from distributed_fs.logger import log_operation
from distributed_fs.paths import DEFAULT_PERMISSION

# Operations granted to non-owners for each permission level.
_GRANTS = {
    "read": ("full", "writable", "readonly"),
    "write": ("full", "writable"),
    "delete": ("full",),
}


def get_level(file_id):
    return load_permissions().get(file_id, DEFAULT_PERMISSION)


def set_level(file_id, level):
    def mutate(data):
        data[file_id] = level
    update_permissions(mutate)


def remove_level(file_id):
    def mutate(data):
        data.pop(file_id, None)
    update_permissions(mutate)


def check_access(username, owner, file_id, operation):
    """Return True if ``username`` may perform ``operation`` on the file.

    The verification is recorded in the operation log.
    """
    level = get_level(file_id)
    if username == owner:
        granted = True
    else:
        granted = level in _GRANTS.get(operation, ())
    log_operation(username, "PERMISSION_CHECK", file_id, level,
                  "GRANTED" if granted else "DENIED", f"operation={operation}")
    return granted


def verify_access(username, owner, file_id, operation):
    """Raise PermissionDenied when access is not granted."""
    if not check_access(username, owner, file_id, operation):
        raise PermissionDenied("Permission denied.")
