"""Operation log writer (logs/operations.log)."""

import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, LOG_FILE

_log_lock = threading.Lock()


def _fmt(value):
    text = "-" if value is None or value == "" else str(value)
    return text.replace("\n", " ")


def log_operation(user_id, client_id, operation, target, result, detail=""):
    """Append one entry: time, user, client, operation type, target, result, detail."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (f"{timestamp} | user={_fmt(user_id)} | client={_fmt(client_id)} | "
            f"operation={_fmt(operation)} | target={_fmt(target)} | "
            f"result={_fmt(result)} | detail={_fmt(detail)}\n")
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
