"""Operation logging to logs/operations.log."""

import os
from datetime import datetime

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def log_operation(user, operation, target, result, **details):
    """Append one log entry: time, user, operation, target, details, result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        f"time={stamp}",
        f"user={user or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
    ]
    for key, value in details.items():
        fields.append(f"{key}={value}")
    fields.append(f"result={result}")
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(" | ".join(fields) + "\n")
