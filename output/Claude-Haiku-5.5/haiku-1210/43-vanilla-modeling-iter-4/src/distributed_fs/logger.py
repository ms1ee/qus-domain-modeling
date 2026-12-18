"""Operation log writer (logs/operations.log)."""
import os
import threading
from datetime import datetime

from .constants import LOG_FILE, LOGS_DIR

_lock = threading.Lock()


def log_operation(user_id, operation, target, result, detail=""):
    """Append one entry to the operation log."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | detail={detail or '-'}\n"
    )
    with _lock:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, operation, target, level, granted):
    """Record a permission verification result."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"operation={operation}, permission={level}",
    )
