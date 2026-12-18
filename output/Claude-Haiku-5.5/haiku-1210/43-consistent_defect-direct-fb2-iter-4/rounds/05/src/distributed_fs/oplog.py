"""Operation logging to logs/system.log and logs/operations.log."""

import os
import threading
import time

from distributed_fs import settings

_LOCK = threading.Lock()
_APPEND_RETRIES = 10


def _append(path, line):
    for attempt in range(_APPEND_RETRIES):
        try:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
            return
        except PermissionError:
            if attempt == _APPEND_RETRIES - 1:
                raise
            time.sleep(0.02)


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
    ]) + "\n"
    with _LOCK:
        os.makedirs(settings.LOGS_DIR, exist_ok=True)
        for path in (settings.SYSTEM_LOG_FILE, settings.OPERATIONS_LOG_FILE):
            _append(path, line)
