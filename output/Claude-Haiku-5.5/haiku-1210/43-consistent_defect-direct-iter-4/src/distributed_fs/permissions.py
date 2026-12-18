"""Access control: permission levels and verification with logging."""
from distributed_fs.errors import FSError
from distributed_fs.logger import log_event

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")

_ALIASES = {
    "full": "full",
    "shared": "full",
    "writable": "writable",
    "readonly": "readonly",
    "private": "private",
}

_GRANTS = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}


def normalize_permission(value):
    """Return canonical permission level or raise FSError."""
    key = str(value or "").strip().lower()
    if key not in _ALIASES:
        raise FSError("Invalid permission. Use writable, readonly, or private.")
    return _ALIASES[key]


def is_allowed(level, operation, is_owner=False):
    """Return True if the operation is permitted. Owners always have full access."""
    if is_owner:
        return True
    return operation in _GRANTS.get(level, frozenset())


def check_permission(username, client_id, operation, file_id, level, is_owner=False):
    """Verify permission and record the verification in the operation log."""
    granted = is_allowed(level, operation, is_owner)
    log_event(
        username,
        client_id,
        "PERMISSION_CHECK",
        file_id,
        "granted" if granted else "denied",
        permission=level,
        details=f"operation={operation}",
    )
    return granted
