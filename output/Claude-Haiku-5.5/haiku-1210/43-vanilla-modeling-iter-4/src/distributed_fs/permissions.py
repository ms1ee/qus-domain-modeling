"""Access control rules for the four permission levels."""
from .constants import PERMISSION_DENIED_MESSAGE
from .errors import FSError
from .logger import log_permission_check

_RULES = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset({"read", "write", "delete"}),  # owner only
}


def is_allowed(username, owner, level, operation):
    """Return True if username may perform operation on a file with level."""
    rule = _RULES.get(level)
    if rule is None:
        return False
    if level == "private" and username != owner:
        return False
    return operation in rule


def enforce(username, operation, file_id, owner, level):
    """Check permission, record the verification in the log, raise if denied."""
    granted = is_allowed(username, owner, level, operation)
    log_permission_check(username, operation, file_id, level, granted)
    if not granted:
        raise FSError(PERMISSION_DENIED_MESSAGE)
