"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user_id, operation, target, result, details=""):
    """Append one line describing an operation.

    Each line contains time, user ID, operation type, target file, result and details.
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | details={details or '-'}\n"
    )
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
