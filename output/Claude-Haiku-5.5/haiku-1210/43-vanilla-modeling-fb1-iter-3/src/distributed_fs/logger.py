"""Operation logging to logs/operations.log."""

import datetime
import os
import threading

from distributed_fs.config import LOGS_DIR, OPERATION_LOG_FILE

_log_lock = threading.Lock()


def log_operation(user_id, operation, target="-", result="-", permission="-", verification="-"):
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    fields = [
        timestamp,
        f"pid={os.getpid()}",
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
        f"permission={permission or '-'}",
        f"verification={verification}",
    ]
    line = " | ".join(fields)
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _log_lock:
        with open(OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
