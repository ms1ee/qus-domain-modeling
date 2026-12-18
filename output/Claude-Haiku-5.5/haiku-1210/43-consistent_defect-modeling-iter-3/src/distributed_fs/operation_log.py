"""Operation logging to logs/system.log and logs/operations.log."""

import os
import threading
from datetime import datetime

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_LOCK = threading.Lock()


def log_operation(user_id, operation, target="-", permission="-", result="-"):
    """Append one log entry containing time, user, operation, target, permission and result."""
    timestamp = datetime.now().isoformat(timespec="seconds")
    line = (
        f"{timestamp} | user={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | permission={permission or '-'} | "
        f"result={result or '-'}\n"
    )
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
    except OSError:
        return
    with _LOCK:
        for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
            try:
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
            except OSError:
                pass
