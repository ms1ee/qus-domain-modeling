"""Access control: full, writable, readonly, private."""
from distributed_fs.operation_log import log_operation


def check_access(level, owner, username, operation):
    """Return True if username may perform operation (read/write/delete)."""
    if username is not None and username == owner:
        return True
    if level == "full":
        return True
    if level == "writable":
        return operation in ("read", "write")
    if level == "readonly":
        return operation == "read"
    return False  # private or unknown levels: owner only


def verify_access(username, owner, level, operation, file_id):
    """Check access and record the verification in the operation log."""
    granted = check_access(level, owner, username, operation)
    result = ("GRANTED" if granted else "DENIED") + " (%s)" % operation
    log_operation(username, "PERMISSION_CHECK", file_id, level, result)
    return granted
