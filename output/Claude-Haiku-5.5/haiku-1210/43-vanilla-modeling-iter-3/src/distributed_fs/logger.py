"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs import paths

_log_lock = threading.Lock()


def _clean(value):
    text = "-" if value is None or value == "" else str(value)
    return text.replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target, result, details=""):
    """Append one entry to the operation log."""
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id)} | op={_clean(operation)} | "
        f"target={_clean(target)} | result={_clean(result)} | details={_clean(details)}\n"
    )
    with _log_lock:
        with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
