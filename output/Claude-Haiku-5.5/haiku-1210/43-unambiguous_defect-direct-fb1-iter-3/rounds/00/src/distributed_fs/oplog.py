"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, LOG_FILE

_log_lock = threading.Lock()


def log_operation(user, operation, target, result, details=None):
    """Append one entry: time, user, operation, target, result and extra details."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        stamp,
        f"user={user if user is not None else '-'}",
        f"operation={operation}",
        f"target={target if target is not None else '-'}",
        f"result={result}",
    ]
    for key, value in (details or {}).items():
        parts.append(f"{key}={value}")
    line = " | ".join(parts) + "\n"
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
