"""Operation logging to logs/operations.log and logs/system.log."""
import datetime
import os
import threading

from distributed_fs import settings

_LOCK = threading.Lock()


def _clean(value):
    return str(value).replace("\n", " ").replace("\r", " ")


def log_event(user_id, operation, target="-", result="-", permission="-", detail=""):
    """Append one audit line to both log files.

    Format: time | user | operation | target | permission | result | detail
    """
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id)} | operation={_clean(operation)} | "
        f"target={_clean(target)} | permission={_clean(permission)} | "
        f"result={_clean(result)} | detail={_clean(detail)}\n"
    )
    try:
        os.makedirs(settings.LOGS_DIR, exist_ok=True)
        with _LOCK:
            for path in (settings.OPERATIONS_LOG, settings.SYSTEM_LOG):
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(line)
    except OSError:
        pass
