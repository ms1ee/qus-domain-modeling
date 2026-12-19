"""Operation and system logging to logs/operations.log and logs/system.log."""

import os
import threading
import time

from distributed_fs.config import LOGS_DIR, OPERATIONS_LOG, SYSTEM_LOG

_log_lock = threading.Lock()


def log_event(user, operation, target, result, details=""):
    """Append one log entry: time, user ID, operation, target, result, details."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{stamp} | user={user or '-'} | op={operation} | "
        f"target={target or '-'} | result={result}"
    )
    if details:
        line += f" | {details}"
    line += "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _log_lock:
            for path in (OPERATIONS_LOG, SYSTEM_LOG):
                with open(path, "a", encoding="utf-8") as f:
                    f.write(line)
    except OSError:
        pass
