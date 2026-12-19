"""Operation logging to logs/operations.log and logs/system.log."""

import os
import threading
import time

from distributed_fs.config import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_LOCK = threading.Lock()


def _text(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\n", " ")


def log_operation(user_id, operation, target=None, permission=None, result=None):
    """Append one audit line: time, user, operation, target, permission level and result."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_text(user_id)} | op={_text(operation)} "
        f"| target={_text(target)} | permission={_text(permission)} | result={_text(result)}\n"
    )
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _LOCK:
        for path in (OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE):
            try:
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
            except OSError:
                pass
