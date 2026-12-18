"""Operation logging to logs/system.log and logs/operations.log."""

import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG, SYSTEM_LOG

_log_lock = threading.Lock()


def log_event(user_id, operation, target, result, details=""):
    """Append one log entry: time, user, operation, target, result, details."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id} | operation={operation} "
        f"| target={target} | result={result}"
    )
    if details:
        line += f" | {details}"
    line += "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _log_lock:
            for path in (SYSTEM_LOG, OPERATIONS_LOG):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
