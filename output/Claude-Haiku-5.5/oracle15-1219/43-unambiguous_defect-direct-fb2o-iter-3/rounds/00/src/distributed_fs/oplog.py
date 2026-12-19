"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs.settings import LOGS_DIR, OPERATIONS_LOG

_log_lock = threading.Lock()


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, op_type, target, result, details=""):
    """Append one operation record to the operations log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id)} | op={_clean(op_type)} | "
        f"target={_clean(target)} | result={_clean(result)} | details={_clean(details)}\n"
    )
    with _log_lock:
        with open(OPERATIONS_LOG, "a", encoding="utf-8") as fh:
            fh.write(line)
