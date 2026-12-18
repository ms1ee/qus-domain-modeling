"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs.settings import LOGS_DIR, OPERATION_LOG

_log_lock = threading.Lock()


def log_operation(user_id, operation, target=None, result="", details=""):
    """Append one entry to the operation log.

    Each entry contains time, user ID, operation type, target file, result and details.
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = "{} | user={} | operation={} | target={} | result={} | details={} | pid={}\n".format(
        timestamp,
        user_id if user_id else "-",
        operation,
        target if target else "-",
        result if result else "-",
        details if details else "-",
        os.getpid(),
    )
    with _log_lock:
        with open(OPERATION_LOG, "a", encoding="utf-8") as handle:
            handle.write(line)
