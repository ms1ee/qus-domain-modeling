"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def log_operation(user_id, operation, target, result, details=""):
    """Append one log entry: time, user, operation, target, result and details."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    clean_details = str(details or "-").replace("\n", " ")
    line = (
        f"{timestamp} | user={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | result={result} | details={clean_details}\n"
    )
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
