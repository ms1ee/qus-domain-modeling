"""Operation logging to logs/operations.log."""

import os
import threading
from datetime import datetime

from distributed_fs.config import LOG_FILE

_WRITE_LOCK = threading.Lock()


class OperationLogger:
    """Appends one line per event: time, user, operation, target, permission, verification, result."""

    def __init__(self, path=LOG_FILE):
        self.path = path

    def log(self, user_id, operation_type, target_file, result,
            permission_level="-", verification="-"):
        fields = [
            f"time={datetime.now().isoformat(timespec='seconds')}",
            f"user={user_id or '-'}",
            f"operation={operation_type}",
            f"target={target_file or '-'}",
            f"permission={permission_level or '-'}",
            f"verification={verification or '-'}",
            f"result={result}",
        ]
        line = " | ".join(fields)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with _WRITE_LOCK:
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        return line

    def read_lines(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                return [line.rstrip("\n") for line in handle]
        except OSError:
            return []
