"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs import settings

_log_lock = threading.Lock()


def _clean(text):
    return str(text).replace("\r", " ").replace("\n", " ")


def log_operation(user, operation, target="-", result="-", details=""):
    """Append one entry to the operation log.

    Format: time | user | op | target | result | details
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user or '-')} | op={_clean(operation)} | "
        f"target={_clean(target or '-')} | result={_clean(result)} | "
        f"details={_clean(details or '-')}\n"
    )
    with _log_lock:
        try:
            os.makedirs(settings.LOGS_DIR, exist_ok=True)
            with open(settings.LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass
