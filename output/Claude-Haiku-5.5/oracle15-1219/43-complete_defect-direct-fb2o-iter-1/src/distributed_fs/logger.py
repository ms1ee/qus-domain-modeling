"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE


class OperationLogger:
    """Appends one line per operation to the operations log."""

    def __init__(self, path=LOG_FILE):
        self.path = path
        self._lock = threading.Lock()

    def log(self, user_id, op_type, target, result, details=""):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        text = str(details or "-").replace("\n", " ").replace("\r", " ")
        line = (
            f"{timestamp} | user={user_id or '-'} | op={op_type} | "
            f"target={target or '-'} | result={result} | details={text}\n"
        )
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(line)


operation_logger = OperationLogger()
