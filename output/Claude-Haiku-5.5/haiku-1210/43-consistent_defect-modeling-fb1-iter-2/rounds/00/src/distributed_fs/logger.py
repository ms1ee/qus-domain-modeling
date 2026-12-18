"""Operation logging to logs/system.log and logs/operations.log."""

import os
from datetime import datetime

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE


def log_event(user_id, operation, target, result, details=""):
    """Append one log entry: time, user ID, operation, target, result, details."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.now().isoformat(timespec="seconds")
    line = (
        f"{timestamp} | user_id={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | result={result} | details={details or '-'}\n"
    )
    for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
        try:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass
