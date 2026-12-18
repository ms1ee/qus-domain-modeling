"""Operation audit log written to logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATION_LOG

_LOCK = threading.Lock()


def _clean(value):
    text = "-" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ").strip()
    return text or "-"


def log_operation(user_id, operation, target="-", result="SUCCESS", details=""):
    """Append one entry: time, user ID, operation, target, result and details."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (f"{stamp} | user={_clean(user_id)} | op={_clean(operation)} | "
            f"target={_clean(target)} | result={_clean(result)} | details={_clean(details)}\n")
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _LOCK:
            with open(OPERATION_LOG, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass
