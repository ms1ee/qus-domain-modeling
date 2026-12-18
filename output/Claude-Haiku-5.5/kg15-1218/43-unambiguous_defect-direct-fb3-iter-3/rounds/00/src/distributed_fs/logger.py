"""Operation logging to logs/operations.log."""

import datetime
import os
import threading

from distributed_fs.config import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def log_operation(user_id, operation, target, result, detail=""):
    """Append one audit record: time, user, operation, target, result, detail."""
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    clean_detail = str(detail or "-").replace("\r", " ").replace("\n", " ")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | detail={clean_detail}\n"
    )
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
