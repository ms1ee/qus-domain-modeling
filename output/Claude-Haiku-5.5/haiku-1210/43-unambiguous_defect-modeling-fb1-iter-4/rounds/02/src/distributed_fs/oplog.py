"""Operation log writer (logs/operations.log)."""

import datetime
import os
import threading

from distributed_fs import paths

_LOCK = threading.Lock()


def _clean(value):
    text = str(value) if value not in (None, "") else "-"
    return text.replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target, result, details=""):
    """Append one line: time | user | operation | target | result | details."""
    timestamp = datetime.datetime.now().isoformat(timespec="milliseconds")
    line = " | ".join([
        timestamp,
        f"user={_clean(user_id)}",
        f"op={_clean(operation)}",
        f"target={_clean(target)}",
        f"result={_clean(result)}",
        f"details={_clean(details)}",
    ])
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    with _LOCK:
        with open(paths.OPLOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
