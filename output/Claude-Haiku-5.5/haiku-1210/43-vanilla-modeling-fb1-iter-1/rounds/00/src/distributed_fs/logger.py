"""Operation logging to logs/operations.log."""
import os
from datetime import datetime

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target, result, details=""):
    """Append one entry to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.now().isoformat(timespec="seconds")
    parts = [
        timestamp,
        f"user={user_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if details:
        parts.append(details)
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(" | ".join(parts) + "\n")
