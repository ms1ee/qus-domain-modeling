"""Operation logging to logs/operations.log."""

import os
import threading
import time

from . import paths

_write_lock = threading.Lock()


def log_operation(user, operation, target, result, extra=None):
    """Append one log entry: time, user, operation, target, result, extras."""
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        timestamp,
        f"user={user}",
        f"operation={operation}",
        f"target={target}",
        f"result={result}",
    ]
    for key, value in (extra or {}).items():
        parts.append(f"{key}={value}")
    line = " | ".join(parts) + "\n"
    with _write_lock:
        with open(paths.OPERATION_LOG, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user, operation, target, permission, result):
    """Record a permission verification: user, operation, file, level, result."""
    log_operation(
        user,
        "PERMISSION_CHECK",
        target,
        result,
        {"operation": operation, "permission": permission},
    )


def log_cache_event(user, file_name, hit):
    """Record a local cache hit or miss."""
    log_operation(
        user or "anonymous",
        "CACHE_HIT" if hit else "CACHE_MISS",
        file_name,
        "HIT" if hit else "MISS",
    )
