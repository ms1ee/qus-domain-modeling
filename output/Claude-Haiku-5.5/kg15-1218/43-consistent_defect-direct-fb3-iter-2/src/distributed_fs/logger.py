"""Operation logging to logs/system.log and logs/operations.log."""

import os
import threading

from distributed_fs import config
from distributed_fs.errors import FSError  # noqa: F401  (re-export convenience not used)

_log_lock = threading.Lock()


def log(user, operation, target, result, detail=""):
    """Append one log entry: time, user, operation, target, result, detail."""
    parts = [
        config.now_text(),
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if detail:
        parts.append(detail)
    line = " | ".join(parts) + "\n"
    try:
        os.makedirs(config.LOGS_DIR, exist_ok=True)
        with _log_lock:
            with open(config.SYSTEM_LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
            with open(config.OPERATIONS_LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass
