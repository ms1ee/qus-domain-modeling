"""Operation and system logging to logs/operations.log and logs/system.log."""
import os
import threading
import time

from distributed_fs import paths

_write_lock = threading.Lock()


def _append(path, line):
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    with _write_lock:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def log_operation(user_id, operation, target, result, details=""):
    """Append an operation record to both log files."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        timestamp,
        f"user={user_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if details:
        parts.append(details)
    line = " | ".join(parts)
    _append(paths.OPERATIONS_LOG, line)
    _append(paths.SYSTEM_LOG, line)


def log_permission_check(user_id, operation, target, permission_level, granted):
    """Record the outcome of a permission verification."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"requested_operation={operation} | permission_level={permission_level}",
    )
