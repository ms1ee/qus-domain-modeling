"""Operation logging to logs/operations.log."""

import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR, ensure_dir

_log_lock = threading.Lock()


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user, operation, target, result, details=""):
    """Append one entry: time | user | operation | target | result | details."""
    ensure_dir(LOGS_DIR)
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user if user else '-'}",
        f"op={operation}",
        f"target={target if target else '-'}",
        f"result={result}",
    ]
    if details:
        fields.append(str(details))
    line = " | ".join(_clean(field) for field in fields) + "\n"
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
