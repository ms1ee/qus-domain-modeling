"""Operation logging to logs/operations.log and logs/system.log."""

import os
import threading
import time

from distributed_fs import settings

_LOCK = threading.Lock()


def record(user_id, operation, target, result, detail=""):
    """Append one log entry: time, user, operation, target, result and detail."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        stamp,
        f"user={user_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if detail:
        parts.append(detail)
    line = " | ".join(parts) + "\n"
    try:
        os.makedirs(settings.LOGS_DIR, exist_ok=True)
        with _LOCK:
            for path in (settings.OPERATIONS_LOG, settings.SYSTEM_LOG):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
