"""Operation log writer (logs/operations.log)."""

import os
import threading
import time

from distributed_fs.settings import LOG_FILE

_WRITE_LOCK = threading.Lock()


def _clean(value):
    text = str(value)
    return text.replace("\r", " ").replace("\n", " ")


class OperationLogger:
    """Appends one line per operation to the operation log."""

    def __init__(self, path=LOG_FILE):
        self.path = path

    def log(self, user_id, operation, target="-", permission="-", result="-", detail=""):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        fields = [
            timestamp,
            f"user={_clean(user_id)}",
            f"op={_clean(operation)}",
            f"target={_clean(target)}",
            f"permission={_clean(permission)}",
            f"result={_clean(result)}",
        ]
        if detail:
            fields.append(f"detail={_clean(detail)}")
        line = " | ".join(fields) + "\n"
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with _WRITE_LOCK:
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(line)
