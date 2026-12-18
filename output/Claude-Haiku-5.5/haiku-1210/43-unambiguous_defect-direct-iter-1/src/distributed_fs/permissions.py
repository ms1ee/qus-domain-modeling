"""Permission levels, access rules and permission check logging."""
from distributed_fs.logger import log_operation

PERMISSION_LEVELS = ("full", "writable", "readonly", "private")


def check_access(user, owner, level, operation):
    """Return True when user may perform operation on a file with the given owner and level.

    Rules:
      full      - read, write and delete for everyone.
      writable  - read and write for everyone; no deletion.
      readonly  - read for everyone; no writes; deletion by owner only.
      private   - read, write and delete by owner only.
    Creating a file is always allowed for its owner.
    """
    if level not in PERMISSION_LEVELS:
        return False
    is_owner = user == owner
    if operation == "create":
        return is_owner
    if operation == "read":
        if level == "private":
            return is_owner
        return True
    if operation == "write":
        if level in ("full", "writable"):
            return True
        if level == "readonly":
            return False
        return is_owner
    if operation == "delete":
        if level == "full":
            return True
        if level == "writable":
            return False
        return is_owner
    return False


def check_and_log(user, operation, target, owner, level):
    """Verify access and record the verification in the operation log."""
    allowed = check_access(user, owner, level, operation)
    log_operation(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        "operation={} owner={} permission={}".format(operation, owner, level),
    )
    return allowed
