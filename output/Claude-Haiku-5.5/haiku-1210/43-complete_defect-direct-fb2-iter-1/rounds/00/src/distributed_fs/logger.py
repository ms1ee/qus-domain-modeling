"""Operation logging to logs/operations.log."""
import os
import threading

from distributed_fs.paths import LOG_FILE, LOGS_DIR
from distributed_fs.utils import timestamp

_log_lock = threading.Lock()


def log_operation(user_id, operation, target, result, details=""):
    """Append one entry to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    line = (f"{timestamp()} | user={user_id} | operation={operation} "
            f"| target={target} | result={result}")
    if details:
        line += f" | {details}"
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
