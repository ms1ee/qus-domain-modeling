"""Operation log writer (logs/operations.log)."""
import os
import threading
from datetime import datetime

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def log_operation(user, operation, target, result, details=""):
    """Append one entry to the operation log."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if details:
        fields.append(details)
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _LOCK:
            with open(LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass


def log_permission_check(user, operation, target, level, granted):
    """Record a permission verification (user, operation, target, level, result)."""
    log_operation(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"requested={operation} permission={level}",
    )
