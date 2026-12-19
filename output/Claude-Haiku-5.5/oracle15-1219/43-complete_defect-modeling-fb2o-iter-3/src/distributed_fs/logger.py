"""Operation logging to logs/operations.log."""

import datetime
import threading

from distributed_fs.config import LOG_FILE, LOGS_DIR, read_json  # noqa: F401

import os

_log_lock = threading.Lock()


def log_operation(user_id, operation, target_file, result, permission_level="-", extra=""):
    """Append one operation record to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | operation={operation} | "
        f"target={target_file or '-'} | permission={permission_level or '-'} | "
        f"result={result}"
    )
    if extra:
        line += f" | {extra}"
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def log_permission_check(user_id, operation, target_file, permission_level, granted):
    """Record a permission verification result."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target_file,
        "GRANTED" if granted else "DENIED",
        permission_level,
        extra=f"requested_operation={operation}",
    )
