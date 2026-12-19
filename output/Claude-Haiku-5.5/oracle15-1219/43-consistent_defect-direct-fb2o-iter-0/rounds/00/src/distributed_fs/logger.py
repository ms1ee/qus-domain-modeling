"""Operation logging to logs/system.log and logs/operations.log."""

import os
import threading

from distributed_fs.settings import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE, now_iso

_THREAD_LOCK = threading.Lock()


def log_event(user, operation, target, result, detail=""):
    """Append one line describing an operation to both log files."""
    parts = [
        now_iso(),
        f"user={user}",
        f"op={operation}",
        f"target={target}",
        f"result={result}",
    ]
    if detail:
        parts.append(detail)
    line = " | ".join(parts) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _THREAD_LOCK:
            for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
