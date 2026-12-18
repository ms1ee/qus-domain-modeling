"""Operation log writer (logs/operations.log)."""
import datetime
import os
import threading

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_WRITE_LOCK = threading.Lock()


class OperationLogger:
    """Appends one line per operation to logs/operations.log."""

    def log(self, user_id, operation_type, target_file,
            permission_level="-", verification="-", result="-"):
        timestamp = datetime.datetime.now().isoformat(timespec="seconds")
        line = (f"{timestamp} | user={user_id or '-'} | operation={operation_type} | "
                f"target={target_file or '-'} | permission={permission_level or '-'} | "
                f"verification={verification or '-'} | result={result or '-'}\n")
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _WRITE_LOCK:
            with open(LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
