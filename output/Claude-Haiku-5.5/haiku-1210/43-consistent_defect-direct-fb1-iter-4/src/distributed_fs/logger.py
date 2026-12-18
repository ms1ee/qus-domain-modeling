"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
import time

from distributed_fs import paths

_log_lock = threading.Lock()


def log_event(user_id, operation, target="-", result="SUCCESS", details=""):
    """Append one log entry: time, user ID, operation, target, result, details."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | details={details or '-'}\n"
    )
    with _log_lock:
        try:
            os.makedirs(paths.LOGS_DIR, exist_ok=True)
        except OSError:
            return
        for path in (paths.SYSTEM_LOG, paths.OPERATIONS_LOG):
            try:
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
            except OSError:
                pass
