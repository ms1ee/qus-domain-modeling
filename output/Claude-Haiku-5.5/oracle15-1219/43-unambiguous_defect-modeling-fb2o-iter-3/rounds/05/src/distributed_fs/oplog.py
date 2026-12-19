"""Operation log writer (logs/operations.log)."""

import os
import threading

from distributed_fs.common import LOG_FILE, LOGS_DIR, now_iso

_log_lock = threading.Lock()


def log_operation(user_id, operation, target="-", result="-", **details):
    """Append one line to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    parts = [
        f"time={now_iso()}",
        f"user={user_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    parts.extend(f"{key}={value}" for key, value in details.items())
    line = " | ".join(parts)
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
