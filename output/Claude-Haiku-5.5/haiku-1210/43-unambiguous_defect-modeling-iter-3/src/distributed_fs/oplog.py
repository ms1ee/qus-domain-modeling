"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs import paths

_log_lock = threading.Lock()


def log_operation(user_id, operation, target="-", permission="-", result="-"):
    """Append one entry to the operation log.

    Each line contains time, user ID, operation type, target file,
    permission level and result.
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} "
        f"| target={target or '-'} | permission={permission or '-'} "
        f"| result={result or '-'}\n"
    )
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    with _log_lock:
        with open(paths.log_file(), "a", encoding="utf-8") as handle:
            handle.write(line)
