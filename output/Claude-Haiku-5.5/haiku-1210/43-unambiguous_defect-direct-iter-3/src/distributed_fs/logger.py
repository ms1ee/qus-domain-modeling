"""Operation logging to logs/operations.log."""

import os
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG


class OperationLogger:
    """Appends one line per operation. Stateless, so it is cheap to create."""

    def log(self, user, operation, target, result, detail=""):
        os.makedirs(LOGS_DIR, exist_ok=True)
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        line = (
            f"{timestamp} | pid={os.getpid()} | user={user or '-'} | "
            f"op={operation} | target={target or '-'} | result={result} | "
            f"detail={detail or '-'}"
        )
        with open(OPERATIONS_LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def permission(self, user, operation, target, level, granted):
        """Record a permission verification (user, operation, file, level, result)."""
        self.log(
            user,
            "PERMISSION_CHECK",
            target,
            "GRANTED" if granted else "DENIED",
            f"operation={operation}; permission_level={level}",
        )
