"""Operation and system logging into logs/operations.log and logs/system.log."""

import os
import threading
import time

from distributed_fs import paths

_write_lock = threading.Lock()


def log_event(user, operation, target="-", result="-", details=""):
    """Append one log entry to both log files.

    Each entry contains time, user ID, operation type, target, result and details.
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        timestamp,
        "user=%s" % (user or "-"),
        "op=%s" % operation,
        "target=%s" % (target or "-"),
        "result=%s" % (result or "-"),
    ]
    if details:
        parts.append(details)
    line = " | ".join(parts) + "\n"
    with _write_lock:
        os.makedirs(paths.LOGS_DIR, exist_ok=True)
        for path in (paths.OPERATIONS_LOG, paths.SYSTEM_LOG):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
