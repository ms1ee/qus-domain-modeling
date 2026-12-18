"""Operation log writer: logs/operations.log."""

import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATION_LOG_FILE

_LOCK = threading.Lock()


def log_operation(user_id, operation_type, target_file, result, details=""):
    """Append one entry: time, user ID, operation type, target, result, details."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation_type} | "
        f"target={target_file or '-'} | result={result} | details={details or '-'}\n"
    )
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
