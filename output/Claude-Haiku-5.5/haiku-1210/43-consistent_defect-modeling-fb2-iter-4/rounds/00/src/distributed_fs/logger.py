"""Operation logging to logs/system.log."""
import os
import threading
from datetime import datetime

from .paths import LOGS_DIR, SYSTEM_LOG_FILE

_log_lock = threading.Lock()


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", " ")


def log_event(user_id, operation, target="-", permission_level="-",
              verification="-", result="-"):
    """Append one log line.

    Format: time | user_id | operation | target | permission | verification | result
    """
    timestamp = datetime.now().isoformat(timespec="seconds")
    line = (
        f"{timestamp} | user_id={_clean(user_id)} | operation={_clean(operation)} "
        f"| target={_clean(target)} | permission={_clean(permission_level)} "
        f"| verification={_clean(verification)} | result={_clean(result)}\n"
    )
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _log_lock:
        with open(SYSTEM_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
