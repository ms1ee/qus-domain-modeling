"""Operation logging to logs/operations.log and logs/system.log."""

import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE


class OperationLogger:
    """Appends human-readable audit lines to the log files."""

    _write_lock = threading.Lock()

    def log(self, user_id, operation, target, result, details=""):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        line = (f"{timestamp} | user={user_id or '-'} | op={operation} | "
                f"target={target or '-'} | result={result}")
        if details:
            line += f" | {details}"
        with OperationLogger._write_lock:
            os.makedirs(LOGS_DIR, exist_ok=True)
            for path in (OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line + "\n")

    def log_permission_check(self, user_id, operation, target, permission_level, allowed):
        verdict = "ALLOWED" if allowed else "DENIED"
        self.log(user_id, "PERMISSION_CHECK", target, verdict,
                 f"operation={operation} permission={permission_level}")
