"""Operation log writer: logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_WRITE_LOCK = threading.Lock()


def log_operation(user_id, operation, target, permission, result):
    """Append one entry: time | user | operation | target | permission | result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = " | ".join([
        timestamp,
        str(user_id or "anonymous"),
        str(operation),
        str(target or "-"),
        str(permission or "-"),
        str(result),
    ]) + "\n"
    with _WRITE_LOCK:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
