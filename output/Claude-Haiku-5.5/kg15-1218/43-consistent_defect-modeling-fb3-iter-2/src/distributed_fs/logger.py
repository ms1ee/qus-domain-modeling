"""Operation logging to logs/operations.log and logs/system.log."""

import datetime
import os
import threading

from distributed_fs import config

_LOCK = threading.Lock()


def _timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _append(path, line):
    os.makedirs(config.LOGS_DIR, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def log_operation(user_id, operation, target, result, details=""):
    """Append one log entry with time, user, operation, target and result."""
    parts = [
        _timestamp(),
        "pid=%d" % os.getpid(),
        "user=%s" % (user_id or "-"),
        "operation=%s" % operation,
        "target=%s" % (target or "-"),
        "result=%s" % result,
    ]
    if details:
        parts.append(details)
    line = " | ".join(parts)
    with _LOCK:
        for path in (config.OPERATIONS_LOG, config.SYSTEM_LOG):
            _append(path, line)


def log_permission_check(user_id, operation, target, level, granted):
    """Record a permission verification result."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        "requested=%s permission=%s" % (operation, level),
    )


def log_cache_hit(user_id, target):
    """Record a local cache hit."""
    log_operation(user_id, "CACHE_HIT", target, "HIT", "source=local_cache")
