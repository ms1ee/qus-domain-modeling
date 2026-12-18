"""Operation logging to logs/operations.log."""
import os
import threading
from datetime import datetime

from distributed_fs import paths

_write_lock = threading.Lock()


def _clean(value):
    if value is None or value == "":
        text = "-"
    else:
        text = str(value)
    return text.replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation_type, target_file="-", result="-",
                  permission_level="-", verification="-"):
    """Append one entry to the operation log."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        f"time={timestamp}",
        f"user={_clean(user_id)}",
        f"op={_clean(operation_type)}",
        f"target={_clean(target_file)}",
        f"result={_clean(result)}",
        f"permission={_clean(permission_level)}",
        f"verification={_clean(verification)}",
    ]
    line = " | ".join(fields) + "\n"
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    with _write_lock:
        with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
