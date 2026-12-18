"""Operation logging to logs/operations.log."""

import threading
import time

from distributed_fs.config import LOGS_DIR, OPERATION_LOG_FILE

_LOCK = threading.Lock()


def log_operation(user=None, operation="-", target="-", permission="-",
                  verification="-", result="-"):
    """Append one log entry describing an operation."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user or '-'} | operation={operation} | "
        f"target={target or '-'} | permission={permission or '-'} | "
        f"verification={verification or '-'} | result={result or '-'}\n"
    )
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


import os  # noqa: E402  (kept near usage for clarity of module imports)
