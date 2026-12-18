"""Operation log writer for logs/operations.log."""

import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def _clean(text):
    return str(text).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target, result, permission_level="N/A", verification="N/A"):
    """Append one entry to the operation log."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        f"user={_clean(user_id or 'anonymous')}",
        f"operation={_clean(operation)}",
        f"target={_clean(target or '-')}",
        f"result={_clean(result)}",
        f"permission={_clean(permission_level)}",
        f"verification={_clean(verification)}",
    ]
    line = " | ".join(fields) + "\n"
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _LOCK:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, operation, target, permission_level, granted):
    """Record the outcome of a permission verification."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        f"operation={operation}",
        permission_level,
        "GRANTED" if granted else "DENIED",
    )
