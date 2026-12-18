"""Operation log writer (logs/operations.log)."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user_id, operation, target="-", result="OK", details=""):
    """Append one entry: time | user | operation | target | result | details."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    parts = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if details:
        parts.append(f"details={details}")
    line = " | ".join(parts) + "\n"
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
