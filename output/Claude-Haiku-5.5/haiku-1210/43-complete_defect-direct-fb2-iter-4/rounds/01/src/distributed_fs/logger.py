"""Operation log writer (logs/operations.log)."""

import os
import threading
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR

_write_lock = threading.Lock()


def log_operation(user_id, operation, target="-", result="SUCCESS", details=""):
    """Append one line describing an operation to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    details = str(details).replace("\n", " ")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | details={details}\n"
    )
    with _write_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
