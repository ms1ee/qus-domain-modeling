"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
import time

from distributed_fs import paths

_log_lock = threading.Lock()


def _append(path, line):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def log_event(user_id, operation, target, result, details=""):
    """Append one log entry: time, user ID, operation, target, result and details."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        timestamp,
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if details:
        parts.append(details)
    line = " | ".join(parts)
    with _log_lock:
        for path in (paths.SYSTEM_LOG_FILE, paths.OPERATIONS_LOG_FILE):
            try:
                _append(path, line)
            except OSError:
                pass


def log_permission(user_id, operation, target, level, allowed):
    """Record a permission verification result."""
    log_event(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"requested_op={operation} permission={level}",
    )
