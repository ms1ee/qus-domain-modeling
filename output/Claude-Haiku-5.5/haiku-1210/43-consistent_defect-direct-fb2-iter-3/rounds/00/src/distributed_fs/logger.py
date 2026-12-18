"""Operation logging to logs/system.log and logs/operations.log."""
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG, SYSTEM_LOG
import os

_log_lock = threading.Lock()


def log_event(user, operation, target, result, detail=""):
    """Append one log entry: time, user, operation, target, result and optional detail."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        timestamp,
        f"user={user if user else '-'}",
        f"op={operation}",
        f"target={target if target else '-'}",
        f"result={result}",
    ]
    if detail:
        parts.append(detail)
    line = " | ".join(parts) + "\n"
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _log_lock:
        for path in (SYSTEM_LOG, OPERATIONS_LOG):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
