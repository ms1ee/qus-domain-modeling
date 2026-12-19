"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\n", " ").replace("|", "/")


def log_operation(user_id, operation, target, result, permission=None):
    """Append one operation record to the log file.

    Format: time | user | operation | target | permission | result
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = " | ".join(
        [
            timestamp,
            f"user={_clean(user_id)}",
            f"op={_clean(operation)}",
            f"target={_clean(target)}",
            f"permission={_clean(permission)}",
            f"result={_clean(result)}",
        ]
    )
    with _LOCK:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def log_permission_check(user_id, operation, target, level, allowed):
    """Record the outcome of a permission verification."""
    log_operation(
        user_id,
        f"PERMISSION_CHECK({operation})",
        target,
        "GRANTED" if allowed else "DENIED",
        level,
    )
