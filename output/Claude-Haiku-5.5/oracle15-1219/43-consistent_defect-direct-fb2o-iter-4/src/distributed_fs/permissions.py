"""Access control checks with operation logging."""
from distributed_fs import logger


def check_permission(user, owner, permission, operation, file_name, client_id):
    """Return True if user may perform operation on the file.

    Rules:
      - the owner always has full access;
      - full (shared): read, write and delete;
      - writable: read and write, no delete;
      - readonly: read only;
      - private: owner only.
    Every verification is written to the operation log.
    """
    if user == owner:
        allowed = True
    elif operation == "read":
        allowed = permission in ("full", "writable", "readonly")
    elif operation == "write":
        allowed = permission in ("full", "writable")
    elif operation == "delete":
        allowed = permission == "full"
    else:
        allowed = False

    logger.log_event(
        client_id,
        user,
        "PERMISSION_CHECK",
        file_name,
        "GRANTED" if allowed else "DENIED",
        "operation={} permission={} owner={}".format(operation, permission, owner),
    )
    return allowed
