"""Access-control rules for the four permission levels."""
from distributed_fs.config import PERMISSION_LEVELS
from distributed_fs.logger import log_operation

# Rights granted to users who are NOT the owner of a file.
# The owner always has full control of their own file.
OPERATION_RIGHTS = {
    "full": frozenset({"read", "write", "delete"}),
    "writable": frozenset({"read", "write"}),
    "readonly": frozenset({"read"}),
    "private": frozenset(),
}


def validate_level(level):
    return level in PERMISSION_LEVELS


def is_allowed(username, owner, level, operation):
    if username == owner:
        return True
    return operation in OPERATION_RIGHTS.get(level, frozenset())


def verify_access(username, owner, level, operation, target):
    """Check access and record the verification in the operation log."""
    allowed = is_allowed(username, owner, level, operation)
    log_operation(
        username,
        f"PERMISSION_CHECK:{operation.upper()}",
        target,
        "GRANTED" if allowed else "DENIED",
        permission=level,
        verification="PASS" if allowed else "FAIL",
    )
    return allowed
