"""Operation logging to logs/system.log and logs/operations.log."""

import datetime
import os
import threading

from distributed_fs.config import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_LOCK = threading.Lock()


def log_event(user_id, operation, target, result, **details):
    """Append one log entry containing time, user, operation, target and result."""
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    fields = [
        timestamp,
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    fields.extend(f"{key}={value}" for key, value in details.items())
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _LOCK:
            for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
