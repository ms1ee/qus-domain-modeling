"""Operation log writer (logs/operations.log)."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def _clean(value):
    if value is None or value == "":
        return "-"
    return str(value).replace("\n", " ").replace("|", "/")


def log_operation(event, user=None, client=None, target=None,
                  result=None, permission=None, detail=None):
    """Append one line describing an operation to the operation log."""
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={_clean(user)}",
        f"client={_clean(client)}",
        f"op={_clean(event)}",
        f"target={_clean(target)}",
        f"permission={_clean(permission)}",
        f"result={_clean(result)}",
    ]
    if detail:
        fields.append(f"detail={_clean(detail)}")
    line = " | ".join(fields) + "\n"
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
