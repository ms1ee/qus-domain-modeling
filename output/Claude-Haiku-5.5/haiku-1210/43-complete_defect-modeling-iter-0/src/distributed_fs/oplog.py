"""Operation logging to logs/operations.log."""

import os
import threading
from datetime import datetime

from distributed_fs.config import LOGS_DIR, OPERATION_LOG

_log_lock = threading.Lock()


def log_operation(user, client_id, operation, target, result, detail=""):
    """Append one operation record.

    Format: time | user | client | operation | target | result | detail
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def clean(value):
        text = "-" if value in (None, "") else str(value)
        return text.replace("\n", " ").replace("\r", " ")

    line = (
        f"{timestamp} | user={clean(user)} | client={clean(client_id)} | "
        f"op={clean(operation)} | target={clean(target)} | "
        f"result={clean(result)} | detail={clean(detail)}\n"
    )
    with _log_lock:
        with open(OPERATION_LOG, "a", encoding="utf-8") as f:
            f.write(line)
