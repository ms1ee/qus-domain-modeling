"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user_id, operation, target_file="-", permission_level="-", result="-"):
    """Append one entry to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = "[%s] user=%s op=%s file=%s permission=%s result=%s\n" % (
        stamp,
        user_id or "-",
        operation,
        target_file or "-",
        permission_level or "-",
        result or "-",
    )
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
