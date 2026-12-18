"""Operation log writer (logs/operations.log)."""

import os
import threading
import time

from distributed_fs import paths

_LOCK = threading.Lock()


def log(username, operation, target, result, detail=""):
    """Append one operation record to the operations log."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (f"{stamp} | user={username} | op={operation} | target={target} | "
            f"result={result} | detail={detail}\n")
    with _LOCK:
        os.makedirs(paths.LOGS_DIR, exist_ok=True)
        with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission(username, operation, target, level, allowed):
    """Record the outcome of a permission verification."""
    log(username, "PERMISSION_CHECK", target,
        "GRANTED" if allowed else "DENIED",
        f"requested={operation} level={level}")
