"""Permission levels and access verification."""

from distributed_fs.config import PERMISSION_MODES
from distributed_fs.logger import log_operation

_RIGHTS = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}


def is_valid_mode(mode):
    return mode in PERMISSION_MODES


def has_access(user_id, operation, owner_id, mode):
    """Pure permission check. The owner always has full access."""
    if user_id == owner_id:
        return True
    return operation in _RIGHTS.get(mode, frozenset())


def check_access(user_id, operation, file_id, owner_id, mode):
    """Check access and record the verification in the operation log."""
    allowed = has_access(user_id, operation, owner_id, mode)
    log_operation(
        user_id,
        f"VERIFY_{operation.upper()}",
        target=file_id,
        result="ALLOWED" if allowed else "DENIED",
        permission=mode,
        verification="PASS" if allowed else "FAIL",
    )
    return allowed
