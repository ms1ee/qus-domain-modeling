"""Operation log writer (logs/operations.log)."""

import os
import threading
import time

from distributed_fs import config

_LOCK = threading.Lock()


def log_operation(user_id, operation, target, result, details=""):
    """Append one entry: time | user | operation | target | result | details."""
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if details:
        fields.append(f"details={details}")
    line = " | ".join(fields) + "\n"
    with _LOCK:
        os.makedirs(config.LOGS_DIR, exist_ok=True)
        with open(config.OPERATIONS_LOG, "a", encoding="utf-8") as handle:
            handle.write(line)
