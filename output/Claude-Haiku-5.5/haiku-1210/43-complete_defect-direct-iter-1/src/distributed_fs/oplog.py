"""Operation log writer (logs/operations.log)."""

import os
import threading
import time

from distributed_fs import paths

_LOCK = threading.Lock()


def log(user, operation, target, result, detail=""):
    """Append one operation record to the log file."""
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (f"{timestamp} | user={user or '-'} | client=client_{os.getpid()} | "
            f"op={operation} | file={target or '-'} | result={result} | "
            f"detail={detail or '-'}\n")
    with _LOCK:
        with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission(user, operation, target, level, granted):
    """Record a permission verification result."""
    log(user, "PERMISSION_CHECK", target,
        "GRANTED" if granted else "DENIED",
        f"operation={operation} permission={level}")
