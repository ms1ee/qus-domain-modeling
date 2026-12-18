"""Permission model and access checks."""
from .logger import log_event
from .settings import load_permissions

DEFAULT_PERMISSION = "private"

# Permission levels that grant each operation to non-owners.
ALLOWED_FOR_OTHERS = {
    "read": ("full", "writable", "readonly"),
    "write": ("full", "writable"),
    "delete": ("full",),
}


def get_permission(file_id, permissions=None):
    if permissions is None:
        permissions = load_permissions()
    return permissions.get(file_id, DEFAULT_PERMISSION)


def can_access(username, owner, permission, operation):
    """Pure permission rule: owners have full access; others depend on level."""
    if username == owner:
        return True
    return permission in ALLOWED_FOR_OTHERS.get(operation, ())


def check_access(username, owner, file_name, operation, file_id=None, log=True, permissions=None):
    """Verify access and record the verification in the operation log."""
    file_id = file_id or f"{owner}_{file_name}"
    permission = get_permission(file_id, permissions)
    granted = can_access(username, owner, permission, operation)
    if log:
        log_event(
            username,
            "PERMISSION_CHECK",
            file_id,
            "GRANTED" if granted else "DENIED",
            permission=permission,
            detail=f"operation={operation}",
        )
    return granted
