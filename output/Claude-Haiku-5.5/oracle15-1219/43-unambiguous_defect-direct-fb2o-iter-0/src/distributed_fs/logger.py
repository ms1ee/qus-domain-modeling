"""Operation logging to logs/operations.log."""

import os
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR


def log_operation(user, operation, target, result, detail=""):
    """Append one entry to the operation log.

    Each line contains: time, user ID, operation type, target file, result
    and optional detail.
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | detail={detail or '-'}\n"
    )
    os.makedirs(LOGS_DIR, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
