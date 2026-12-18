"""Operation logging to logs/system.log and logs/operations.log."""

import threading
import time

from distributed_fs import settings

_LOCK = threading.Lock()


def log_event(user, operation, target, result, detail="", permission=None):
    """Append one log entry containing time, user, operation, target, permission, result."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = " | ".join([
        timestamp,
        "user={}".format(user or "-"),
        "op={}".format(operation),
        "target={}".format(target or "-"),
        "permission={}".format(permission or "-"),
        "result={}".format(result),
        "detail={}".format(detail or "-"),
    ])
    with _LOCK:
        settings.os.makedirs(settings.LOGS_DIR, exist_ok=True)
        for path in (settings.SYSTEM_LOG_FILE, settings.OPERATIONS_LOG_FILE):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
