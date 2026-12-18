"""Operation logging to logs/operations.log."""

import os
import threading
import time

from .config import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user, operation, target, result, detail=""):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user_id={user or '-'} | pid={os.getpid()} | "
        f"operation={operation} | target={target or '-'} | "
        f"result={result} | detail={detail or '-'}\n"
    )
    with _log_lock:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user, operation, target, level, allowed):
    log_operation(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"requested={operation}, permission={level}",
    )
