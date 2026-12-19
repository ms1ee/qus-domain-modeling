"""Access-control rules for the four permission levels."""

from distributed_fs import logger


def check_access(user, owner, level, operation):
    """Pure rule check. operation is one of read, write, delete."""
    if user == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False  # private or unknown levels


def verify(user, owner, level, operation, target):
    """Check access and record the verification in the operation log."""
    granted = check_access(user, owner, level, operation)
    logger.log_operation(user, "PERMISSION_CHECK", target, level,
                         "GRANTED" if granted else "DENIED", operation)
    return granted
