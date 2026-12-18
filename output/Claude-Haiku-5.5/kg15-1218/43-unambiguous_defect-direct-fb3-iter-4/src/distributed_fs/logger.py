"""Operation logging to logs/operations.log."""

import os
import threading
import time

from .paths import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target=None, result="", detail=""):
    """Append one entry: time, user, operation, target, result and detail."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id)} | pid={os.getpid()} | "
        f"op={_clean(operation)} | target={_clean(target)} | "
        f"result={_clean(result)} | detail={_clean(detail)}\n"
    )
    with _log_lock:
        try:
            os.makedirs(LOGS_DIR, exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass
