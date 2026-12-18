"""Operation logging to logs/operations.log and logs/system.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG, SYSTEM_LOG

_log_lock = threading.Lock()


def log(user_id, operation, target, permission_level, result):
    """Append one log entry.

    Each entry contains: time, user ID, operation type, target file,
    permission level and result.
    """
    line = "%s | user=%s | op=%s | target=%s | permission=%s | result=%s\n" % (
        time.strftime("%Y-%m-%d %H:%M:%S"),
        user_id or "-",
        operation,
        target or "-",
        permission_level or "-",
        result,
    )
    with _log_lock:
        os.makedirs(LOGS_DIR, exist_ok=True)
        for path in (OPERATIONS_LOG, SYSTEM_LOG):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
