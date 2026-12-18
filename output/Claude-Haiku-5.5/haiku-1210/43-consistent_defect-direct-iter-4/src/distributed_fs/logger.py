"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
import time

from distributed_fs.config import LOGS_DIR

LOG_FILE_NAMES = ("system.log", "operations.log")
_LOCK = threading.Lock()


def log_event(user, client_id, operation, target, result,
              permission=None, details=None):
    """Append one log entry containing time, user, client, operation, target, permission and result."""
    parts = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user or '-'}",
        f"client={client_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"permission={permission or '-'}",
        f"result={result}",
    ]
    if details:
        parts.append(details)
    line = " | ".join(parts) + "\n"
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        for name in LOG_FILE_NAMES:
            with open(os.path.join(LOGS_DIR, name), "a", encoding="utf-8") as fh:
                fh.write(line)
