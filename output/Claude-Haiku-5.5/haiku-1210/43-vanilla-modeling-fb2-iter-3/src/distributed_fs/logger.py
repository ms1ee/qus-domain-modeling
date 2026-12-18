"""Operation log writer: logs/operations.log."""
import os
import threading

from distributed_fs.paths import LOG_FILE, LOGS_DIR
from distributed_fs.utils import now_iso

_lock = threading.Lock()


def log_operation(user_id, operation, target="-", result="-", permission="-", verification="-"):
    line = (f"{now_iso()} | user={user_id} | operation={operation} | target={target} | "
            f"result={result} | permission={permission} | verification={verification}\n")
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _lock:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
