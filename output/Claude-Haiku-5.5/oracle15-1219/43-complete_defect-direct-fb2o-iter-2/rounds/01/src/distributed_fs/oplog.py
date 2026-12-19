"""Operation log written to logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPLOG_FILE

_log_lock = threading.Lock()


def log_operation(user, operation, target=None, result="SUCCESS", permission=None, detail=None):
    """Append one line describing an operation."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"permission={permission or '-'}",
        f"result={result}",
    ]
    if detail:
        fields.append("detail=" + str(detail).replace("\n", " "))
    line = " | ".join(fields) + "\n"
    with _log_lock:
        with open(OPLOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
