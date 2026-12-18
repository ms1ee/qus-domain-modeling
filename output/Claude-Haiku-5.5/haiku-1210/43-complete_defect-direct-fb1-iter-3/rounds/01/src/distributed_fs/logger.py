"""Operation logging to logs/operations.log."""
import threading
import time

from .config import LOG_FILE, LOGS_DIR
import os

_lock = threading.Lock()


def log_operation(user_id, operation, target="-", result="-", details=""):
    """Append one entry: time, user, operation, target, result, details."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (f"{stamp} | user={user_id} | op={operation} | target={target} "
            f"| result={result} | details={details}\n")
    with _lock:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
