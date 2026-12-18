"""Operation log writer (logs/operations.log)."""

import os
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target, result, detail=""):
    """Append one line to the operation log.

    Each line contains time, user ID, operation type, target, result and detail.
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | detail={detail or '-'}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
