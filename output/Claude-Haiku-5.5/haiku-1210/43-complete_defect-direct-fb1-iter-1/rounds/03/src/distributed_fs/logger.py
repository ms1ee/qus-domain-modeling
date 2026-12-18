"""Operation log writer: logs/operations.log (best-effort; never breaks an operation)."""
import os
import threading
import time

from distributed_fs import paths

_write_lock = threading.Lock()


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target, result, details=""):
    """Append one line: time | user | pid | op | target | result | details."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id)} | pid={os.getpid()} | "
        f"op={_clean(operation)} | target={_clean(target)} | "
        f"result={_clean(result)} | details={_clean(details)}\n"
    )
    try:
        with _write_lock:
            os.makedirs(paths.LOGS_DIR, exist_ok=True)
            with open(paths.LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(line)
    except OSError:
        pass
