"""Operation log writer (logs/operations.log)."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE


class OperationLogger:
    """Appends one line per operation to the operation log."""

    def __init__(self, log_file=None):
        self.log_file = log_file or LOG_FILE
        self._mutex = threading.Lock()

    def log(self, user_id, operation, target, result, detail=""):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        fields = [
            timestamp,
            "user=%s" % (user_id or "-"),
            "pid=%d" % os.getpid(),
            "operation=%s" % operation,
            "target=%s" % (target or "-"),
            "result=%s" % result,
        ]
        if detail:
            fields.append("detail=%s" % str(detail).replace("\n", " "))
        line = " | ".join(fields) + "\n"
        with self._mutex:
            os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
            with open(self.log_file, "a", encoding="utf-8") as handle:
                handle.write(line)
