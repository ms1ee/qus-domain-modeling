"""Operation and system logging to logs/system.log and logs/operations.log."""

import datetime
import os
import threading

from distributed_fs.config import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_LOCK = threading.Lock()


def log_operation(user_id, operation, target, result, details=""):
    """Append one log entry describing an operation."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    line = (
        f"{timestamp} | user={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | result={result} | details={details or '-'}\n"
    )
    with _LOCK:
        for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
