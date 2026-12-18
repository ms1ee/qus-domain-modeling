"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user, operation, target, result, details="-"):
    """Append one audit line: time | user | operation | target | result | details."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = " | ".join([
        stamp,
        f"user={user or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"result={result}",
        f"details={details or '-'}",
    ])
    try:
        with _log_lock:
            os.makedirs(LOGS_DIR, exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
    except OSError:
        pass
