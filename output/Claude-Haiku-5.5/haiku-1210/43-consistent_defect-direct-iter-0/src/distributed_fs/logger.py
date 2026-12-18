"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
import time

from distributed_fs.config import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_log_lock = threading.Lock()


def _write_line(line):
    with _log_lock:
        os.makedirs(LOGS_DIR, exist_ok=True)
        for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
            try:
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            except OSError:
                pass


def log_event(user_id, operation, target, result, details=""):
    """Record one operation: time, user ID, operation, target, result and details."""
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if details:
        fields.append(details)
    _write_line(" | ".join(fields))


def log_permission_check(user_id, operation, target, level, granted):
    """Record the outcome of a permission verification."""
    log_event(
        user_id,
        "PERMISSION_CHECK",
        target,
        "granted" if granted else "denied",
        f"operation={operation} level={level}",
    )
