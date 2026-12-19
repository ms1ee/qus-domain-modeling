"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs import paths


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", " ")


class OperationLogger:
    """Appends one line per operation to the operation log."""

    _lock = threading.Lock()

    def __init__(self, path=paths.OPERATION_LOG_FILE):
        self.path = path

    def log(self, user_id, operation, target, result, permission_level="-", details=""):
        fields = [
            time.strftime("%Y-%m-%d %H:%M:%S"),
            f"user={user_id or '-'}",
            f"operation={operation}",
            f"target={target or '-'}",
            f"permission={permission_level or '-'}",
            f"result={result}",
        ]
        if details:
            fields.append(f"details={details}")
        line = " | ".join(_clean(field) for field in fields) + "\n"
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with self._lock:
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(line)
