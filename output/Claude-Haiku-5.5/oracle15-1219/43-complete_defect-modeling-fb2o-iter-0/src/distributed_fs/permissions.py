"""Access control for the four permission levels."""

from distributed_fs.logger import log_operation

LEVELS = ("full", "writable", "readonly", "private")

# Operations granted to any user for the shared levels.
_LEVEL_RIGHTS = {
    "full": {"read", "write", "delete"},
    "writable": {"read", "write"},      # read and write, but no deletion
    "readonly": {"read"},               # reading only
}


def is_allowed(user, owner, level, operation):
    """Pure permission check (no logging)."""
    if level == "private":
        return user == owner
    return operation in _LEVEL_RIGHTS.get(level, set())


def verify(user, owner, level, operation, target):
    """Check permission and record the verification in the operation log."""
    granted = is_allowed(user, owner, level, operation)
    verdict = "GRANTED" if granted else "DENIED"
    log_operation(
        user,
        "PERMISSION_CHECK",
        target,
        verdict,
        f"permission={level} operation={operation} verification={verdict}",
    )
    return granted
