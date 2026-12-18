"""Operation log writer (logs/operations.log)."""

import os
import threading
import time

from distributed_fs.settings import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user_id, operation, target, result, detail=""):
    """Append one entry: time | user | operation | target | result | detail."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        "user=%s" % (user_id or "-"),
        "op=%s" % operation,
        "target=%s" % (target or "-"),
        "result=%s" % result,
    ]
    if detail:
        fields.append("detail=%s" % detail)
    line = " | ".join(str(f).replace("\n", " ").replace("\r", " ") for f in fields) + "\n"
    with _log_lock:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
