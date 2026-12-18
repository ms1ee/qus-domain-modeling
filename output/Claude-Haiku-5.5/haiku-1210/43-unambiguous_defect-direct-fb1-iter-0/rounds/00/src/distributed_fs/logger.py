"""Operation logging into logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, LOG_FILE

_LOCK = threading.Lock()


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target="-", result="SUCCESS", detail=""):
    """Append one entry to the operation log.

    Each line contains: time, user ID, operation type, target file, result, detail.
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        "user=%s" % _clean(user_id or "-"),
        "op=%s" % _clean(operation),
        "target=%s" % _clean(target or "-"),
        "result=%s" % _clean(result),
        "detail=%s" % _clean(detail or "-"),
    ]
    line = " | ".join(fields) + "\n"
    with _LOCK:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
