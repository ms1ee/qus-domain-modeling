"""Operation log writer: logs/operations.log."""

import threading
import time

from distributed_fs.config import LOGS_DIR, OPERATION_LOG_FILE

_LOCK = threading.Lock()


def log_operation(user, operation, target, result, details=""):
    """Append one audit line.

    Format: time | user=<id> | op=<type> | target=<file> | result=<r> | details=<d>
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = " | ".join([
        timestamp,
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
        f"details={details or '-'}",
    ]) + "\n"
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            with open(OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass  # logging must never break a file operation
