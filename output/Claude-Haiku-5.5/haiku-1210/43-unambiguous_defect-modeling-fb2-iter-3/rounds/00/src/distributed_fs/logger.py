"""Operation log writer (logs/operations.log)."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATION_LOG_FILE


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\n", " ").replace("|", "/")


class OperationLogger:
    _lock = threading.Lock()

    @classmethod
    def log(cls, user_id, operation, target="-", result="-", permission="-", verification="-"):
        line = (
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} | user={_clean(user_id)} "
            f"| operation={_clean(operation)} | target={_clean(target)} "
            f"| result={_clean(result)} | permission={_clean(permission)} "
            f"| verification={_clean(verification)}\n"
        )
        os.makedirs(LOGS_DIR, exist_ok=True)
        with cls._lock:
            with open(OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
