"""Operation log writer for logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, LOG_FILE

_LOCK = threading.Lock()


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target="-", result="-", details=""):
    """Append one entry to the operation log.

    Each line contains: time, user ID, operation type, target file, result
    and optional details.
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        f"user={_clean(user_id)}",
        f"op={_clean(operation)}",
        f"target={_clean(target)}",
        f"result={_clean(result)}",
    ]
    if details:
        fields.append(f"details={_clean(details)}")
    line = " | ".join(fields) + "\n"
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
