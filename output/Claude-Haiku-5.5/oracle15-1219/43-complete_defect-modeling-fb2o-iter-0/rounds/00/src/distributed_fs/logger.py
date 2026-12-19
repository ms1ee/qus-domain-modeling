"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG

_log_lock = threading.Lock()


def log_operation(user_id, operation, target, result, extra=""):
    """Append one entry: time, user ID, operation type, target, result, details."""
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if extra:
        fields.append(extra)
    line = " | ".join(fields) + "\n"
    with _log_lock:
        try:
            os.makedirs(LOGS_DIR, exist_ok=True)
            with open(OPERATIONS_LOG, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass
