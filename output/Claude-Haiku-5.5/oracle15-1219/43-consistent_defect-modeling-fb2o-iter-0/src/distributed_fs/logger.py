"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
import time

from distributed_fs import paths

_write_lock = threading.Lock()


def log(user_id, operation_type, target="-", result="OK", **details):
    """Append one log entry containing time, user, operation, target and result."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (f"{timestamp} | user={user_id} | op={operation_type} "
            f"| target={target} | result={result}")
    for key, value in details.items():
        line += f" | {key}={value}"
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    with _write_lock:
        for path in (paths.SYSTEM_LOG_FILE, paths.OPERATIONS_LOG_FILE):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
