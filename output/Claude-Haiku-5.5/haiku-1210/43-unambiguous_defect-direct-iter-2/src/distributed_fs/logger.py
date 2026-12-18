"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG

_LOCK = threading.Lock()


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", " ").replace("|", "/")


def log_operation(user_id, operation, target, result, **details):
    """Append one log line.

    Each line contains time, user ID, operation type, target, result and
    any extra key=value details.
    """
    parts = [
        f"time={time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"user={_clean(user_id or '-')}",
        f"operation={_clean(operation)}",
        f"target={_clean(target or '-')}",
        f"result={_clean(result)}",
    ]
    parts.extend(f"{key}={_clean(value)}" for key, value in details.items())
    line = " | ".join(parts) + "\n"
    with _LOCK:
        try:
            os.makedirs(LOGS_DIR, exist_ok=True)
            with open(OPERATIONS_LOG, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass
