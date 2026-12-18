"""Operation log writer for logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE


class OperationLogger:
    _guard = threading.Lock()

    def __init__(self, log_file=LOG_FILE):
        self.log_file = log_file

    def log(self, user_id, operation_type, target_file, permission_level, result):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        fields = [
            f"timestamp={timestamp}",
            f"user_id={user_id or '-'}",
            f"operation={operation_type}",
            f"target={target_file or '-'}",
            f"permission={permission_level or '-'}",
            f"result={result}",
        ]
        line = " | ".join(fields) + "\n"
        os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
        with self._guard:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(line)
