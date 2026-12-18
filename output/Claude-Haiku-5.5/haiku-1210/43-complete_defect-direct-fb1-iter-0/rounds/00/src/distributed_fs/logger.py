"""Operation logging to logs/operations.log."""
import os
import threading
import time

from .paths import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user, operation, target="-", result="SUCCESS", permission="-", details=""):
    """Append one entry describing an operation to the operation log."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    details_text = str(details).replace("\n", " ").replace("\r", " ")
    line = (
        f"{timestamp} | user={user} | op={operation} | target={target} | "
        f"permission={permission} | result={result} | details={details_text}\n"
    )
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _log_lock:
            with open(LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass
