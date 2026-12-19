"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs import paths

_write_lock = threading.Lock()


def log_operation(user, operation, target, result, detail=""):
    """Append one entry to the operation log."""
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (f"{timestamp} | pid={os.getpid()} | user={user or '-'} | "
            f"op={operation} | target={target or '-'} | result={result} | "
            f"detail={detail or '-'}\n")
    with _write_lock:
        with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
