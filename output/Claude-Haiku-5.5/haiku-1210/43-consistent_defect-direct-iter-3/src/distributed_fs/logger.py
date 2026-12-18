"""Operation logging to logs/system.log and logs/operations.log."""

import os
import time

from distributed_fs.config import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE


def log_operation(user, operation, target, result, extra=""):
    """Append one log entry containing time, user, operation, target and result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user or '-'} | operation={operation} | "
        f"target={target or '-'} | result={result}"
    )
    if extra:
        line += f" | {extra}"
    line += "\n"
    for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass
