"""Operation logging to logs/operations.log."""

import datetime
import os
import threading

from distributed_fs.config import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user_id, operation, target="-", permission="-", result="-", detail=None):
    """Append one line describing an operation to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    fields = [
        timestamp,
        "user=%s" % (user_id or "-"),
        "op=%s" % operation,
        "target=%s" % (target or "-"),
        "permission=%s" % (permission or "-"),
        "result=%s" % result,
    ]
    if detail:
        fields.append("detail=%s" % detail)
    line = " | ".join(fields) + "\n"
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, requested_op, target, permission, allowed):
    """Record the result of a permission verification."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        permission,
        "ALLOWED" if allowed else "DENIED",
        detail="request=%s" % requested_op,
    )
