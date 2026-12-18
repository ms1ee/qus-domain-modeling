"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs import config

_log_lock = threading.Lock()


def log_operation(user, client_id, operation, target, result, details=""):
    """Append one audit line: time, user, client, operation, target, result."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = "%s | user=%s | client=%s | op=%s | target=%s | result=%s" % (
        timestamp, user, client_id, operation, target, result)
    if details:
        line += " | " + details
    try:
        os.makedirs(config.LOGS_DIR, exist_ok=True)
        with _log_lock:
            with open(config.LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
    except OSError:
        pass
