"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading

from distributed_fs.paths import LOGS_DIR
from distributed_fs.utils import now_str

LOG_FILES = ("system.log", "operations.log")
_log_lock = threading.Lock()


def log_event(user, operation, target, result, detail=""):
    """Append one log line: time, user ID, operation type, target, result and detail."""
    line = "%s | user=%s | operation=%s | target=%s | result=%s | detail=%s\n" % (
        now_str(),
        user or "-",
        operation,
        target or "-",
        result,
        detail or "-",
    )
    with _log_lock:
        try:
            os.makedirs(LOGS_DIR, exist_ok=True)
            for name in LOG_FILES:
                with open(os.path.join(LOGS_DIR, name), "a", encoding="utf-8") as handle:
                    handle.write(line)
        except OSError:
            pass
