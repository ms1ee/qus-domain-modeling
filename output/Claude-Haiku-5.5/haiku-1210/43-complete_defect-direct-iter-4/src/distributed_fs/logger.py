"""Operation logging to logs/operations.log."""
import os
import threading
from datetime import datetime

from distributed_fs import paths

_WRITE_LOCK = threading.Lock()


def log_operation(user, op_type, target, result, permission=None, detail=None):
    """Append one entry to the operation log.

    Each line contains: time, user ID, operation type, target file, optional
    permission level, result, and optional detail.
    """
    fields = [
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user or '-'}",
        f"op={op_type}",
        f"target={target or '-'}",
    ]
    if permission:
        fields.append(f"permission={permission}")
    fields.append(f"result={result}")
    if detail:
        fields.append(f"detail={str(detail).replace(chr(10), ' ')}")
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(paths.LOGS_DIR, exist_ok=True)
        with _WRITE_LOCK:
            with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        # Logging must never break a file operation.
        pass
