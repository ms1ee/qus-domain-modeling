"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_LOCK = threading.Lock()


def log_event(user_id, operation, target, result, detail=""):
    """Append one log line. Fields: time, user, operation, target, result, detail."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = "{} | user={} | operation={} | target={} | result={} | detail={}\n".format(
        timestamp,
        user_id or "-",
        operation,
        target or "-",
        result,
        detail or "-",
    )
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _LOCK:
            for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
