"""Operation log writer (logs/operations.log)."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def log_operation(user, operation, target, result, detail=""):
    """Append one entry to the operation log.

    Each entry contains time, user ID, operation type, target file, result and details.
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    text = (
        f"{timestamp} | user={user or '-'} | op={operation} | target={target or '-'} "
        f"| result={result} | detail={detail or '-'}"
    )
    text = text.replace("\r", " ").replace("\n", " ") + "\n"
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _LOCK:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(text)
