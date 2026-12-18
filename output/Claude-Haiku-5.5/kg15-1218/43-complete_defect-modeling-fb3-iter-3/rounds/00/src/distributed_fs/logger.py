"""Operation logging to logs/operations.log."""

import os
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target="-", result="-", permission="-"):
    """Append one entry to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        "user=%s" % (user_id or "-"),
        "op=%s" % operation,
        "target=%s" % (target or "-"),
        "permission=%s" % (permission or "-"),
        "result=%s" % str(result).replace("\n", " "),
    ]
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(" | ".join(fields) + "\n")
