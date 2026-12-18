"""Operation log writer: logs/operations.log."""
import os
import threading
import time

from distributed_fs import paths

_LOCK = threading.Lock()


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target=None, result=None,
                  permission=None, detail=None):
    """Append one line to the operation log.

    Each line contains: time, user ID, operation type, target file,
    permission level, result and extra detail.
    """
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        "user=" + _clean(user_id),
        "op=" + _clean(operation),
        "target=" + _clean(target),
        "permission=" + _clean(permission),
        "result=" + _clean(result),
        "detail=" + _clean(detail),
    ]
    line = " | ".join(fields) + "\n"
    with _LOCK:
        os.makedirs(paths.LOGS_DIR, exist_ok=True)
        with open(paths.OPERATIONS_LOG, "a", encoding="utf-8") as handle:
            handle.write(line)
