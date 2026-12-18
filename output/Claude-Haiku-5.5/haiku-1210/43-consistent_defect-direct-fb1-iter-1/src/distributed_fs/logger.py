"""Operation logging to logs/system.log and logs/operations.log."""

import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG, SYSTEM_LOG

_log_lock = threading.Lock()


def log_event(user, operation, target, result, detail=""):
    """Append one log record with time, user, operation, target, result and detail."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        stamp,
        f"pid={os.getpid()}",
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if detail:
        parts.append(detail)
    line = " | ".join(parts) + "\n"
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _log_lock:
        for path in (SYSTEM_LOG, OPERATIONS_LOG):
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line)
