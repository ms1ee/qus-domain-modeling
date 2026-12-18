"""Operation and system logging to logs/system.log and logs/operations.log."""

import os
import threading
from datetime import datetime

from distributed_fs.config import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_LOCK = threading.Lock()


def log_event(user_id, operation, target, result, permission="-", extra=""):
    """Append one log entry containing time, user, operation, target, permission and result."""
    timestamp = datetime.now().isoformat(timespec="seconds")
    parts = [
        timestamp,
        f"user_id={user_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"permission={permission or '-'}",
        f"result={result}",
    ]
    if extra:
        parts.append(extra)
    line = " | ".join(parts) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _LOCK:
            for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(line)
    except OSError:
        pass
