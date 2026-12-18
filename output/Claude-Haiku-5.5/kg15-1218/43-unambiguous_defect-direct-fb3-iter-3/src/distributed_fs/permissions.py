"""Permission levels, access verification and permission storage."""

from distributed_fs.config import PERMISSION_LEVELS, PERMISSIONS_FILE, load_json, save_json
from distributed_fs.errors import DFSError, PermissionDenied
from distributed_fs.logger import log_operation

LEVEL_OPERATIONS = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}
VALID_OPERATIONS = frozenset({"read", "write", "delete"})


def load_permissions():
    """Return the mapping file_id -> permission level."""
    data = load_json(PERMISSIONS_FILE, {})
    return data if isinstance(data, dict) else {}


def get_permission(file_id):
    """Return the permission level of a file (defaults to private)."""
    return load_permissions().get(file_id, "private")


def set_permission(file_id, level):
    if level not in PERMISSION_LEVELS:
        raise DFSError(f"Invalid permission level '{level}'.", 400)
    permissions = load_permissions()
    permissions[file_id] = level
    save_json(PERMISSIONS_FILE, permissions)


def remove_permission(file_id):
    permissions = load_permissions()
    if file_id in permissions:
        del permissions[file_id]
        save_json(PERMISSIONS_FILE, permissions)


def is_allowed(username, owner, level, operation):
    """Owners always have access; others follow the permission level."""
    if username == owner:
        return True
    return operation in LEVEL_OPERATIONS.get(level, frozenset())


def verify_permission(username, owner, file_name, level, operation):
    """Verify access, record the result in the log, raise on denial."""
    if operation not in VALID_OPERATIONS:
        raise DFSError("Unsupported operation.", 400)
    allowed = is_allowed(username, owner, level, operation)
    log_operation(
        username,
        "PERMISSION_CHECK",
        file_name,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation}; permission={level}; owner={owner}",
    )
    if not allowed:
        raise PermissionDenied("Permission denied.")
