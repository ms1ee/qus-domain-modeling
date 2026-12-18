"""Operation logging to logs/operations.log."""

import os
import threading

from distributed_fs.paths import LOG_FILE
from distributed_fs.util import now_str


class OperationLogger:
    def __init__(self, path=LOG_FILE):
        self.path = path
        self._lock = threading.Lock()

    def log(self, user_id, operation, target, permission, result):
        line = (
            f"{now_str()} | user={user_id or '-'} | operation={operation} | "
            f"target={target or '-'} | permission={permission or '-'} | result={result}\n"
        )
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(line)


operation_log = OperationLogger()
