"""Operation log writer (logs/operations.log)."""
import os
import threading
from datetime import datetime

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def _clean(value):
    return str(value).replace("\n", " ").replace("\r", " ")


def log_operation(user_id, operation, target_file="-", result="-",
                  permission_level="-", verification="-"):
    """Append one entry: time, user, operation, target, permission, verification, result."""
    timestamp = datetime.now().isoformat(timespec="seconds")
    line = (
        f"{timestamp} | user={_clean(user_id)} | operation={_clean(operation)} "
        f"| target={_clean(target_file)} | permission={_clean(permission_level)} "
        f"| verification={_clean(verification)} | result={_clean(result)}\n"
    )
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _LOCK:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
