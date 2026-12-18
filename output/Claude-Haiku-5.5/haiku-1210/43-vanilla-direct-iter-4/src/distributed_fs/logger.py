"""Operation logging to logs/operations.log."""

import os
import threading

from .config import LOGS_DIR, LOG_FILE, now_str

_log_lock = threading.Lock()


def log_operation(user, operation, target, result, detail=""):
    line = (f"{now_str()} | user={user or '-'} | op={operation} | "
            f"target={target or '-'} | result={result}")
    if detail:
        line += f" | detail={detail}"
    with _log_lock:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
