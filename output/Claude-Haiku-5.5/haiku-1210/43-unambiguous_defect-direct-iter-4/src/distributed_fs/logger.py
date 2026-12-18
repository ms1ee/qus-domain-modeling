"""Operation logging to logs/operations.log."""

import os
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target="-", result="-", details=""):
    """Append one entry to the operation log.

    Each entry holds time, user ID, operation type, target file, result and details.
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        "user=%s" % (user_id or "-"),
        "op=%s" % operation,
        "target=%s" % (target or "-"),
        "result=%s" % result,
    ]
    if details:
        fields.append("details=%s" % details)
    line = " | ".join(_clean(field) for field in fields) + "\n"
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
