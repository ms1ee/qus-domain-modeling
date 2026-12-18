"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs import config

_log_lock = threading.Lock()


def log(user, operation, target, result, details=""):
    """Append one log entry: time, user, operation, target, result, details."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = "{} | user={} | op={} | target={} | result={}".format(
        timestamp, user or "-", operation, target or "-", result
    )
    if details:
        line += " | {}".format(details)
    os.makedirs(config.LOGS_DIR, exist_ok=True)
    with _log_lock:
        with open(config.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")


def log_permission_check(user, operation, target, level, allowed):
    """Record a permission verification."""
    log(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        "requested={} permission={}".format(operation, level),
    )
