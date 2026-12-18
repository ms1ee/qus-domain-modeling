"""Operation log writer: appends one line per operation to logs/operations.log."""

import os
import threading
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR

_write_lock = threading.Lock()


def log_operation(user_id, operation, target="-", result="SUCCESS", permission="-", detail="-"):
    """Append an entry containing time, user, operation, target, permission, result and detail."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        f"pid={os.getpid()}",
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"permission={permission or '-'}",
        f"result={result}",
        f"detail={detail or '-'}",
    ]
    line = " | ".join(str(f).replace("\n", " ") for f in fields)
    with _write_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
