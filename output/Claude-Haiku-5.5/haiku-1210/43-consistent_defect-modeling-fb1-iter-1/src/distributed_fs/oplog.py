"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_LOCK = threading.Lock()


def log_operation(user_id, operation, target, result, details=""):
    """Append one log entry with time, user ID, operation, target, result and details."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user_id={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | result={result} | details={details or '-'}\n"
    )
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _LOCK:
            for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
