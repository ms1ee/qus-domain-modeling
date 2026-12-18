"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR

LOG_FILES = ("system.log", "operations.log")
_log_guard = threading.Lock()


def log_operation(user_id, operation, target="-", result="-", permission="-"):
    """Append one log entry: time, user ID, operation, target, permission, result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id} | op={operation} | target={target} | "
        f"permission={permission} | result={result}\n"
    )
    with _log_guard:
        for name in LOG_FILES:
            with open(os.path.join(LOGS_DIR, name), "a", encoding="utf-8") as handle:
                handle.write(line)
