"""Operation log writer (logs/operations.log)."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_write_lock = threading.Lock()


def log_operation(user_id, op_type, target, result, details=""):
    """Append one line describing an operation to the log file."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={op_type} | "
        f"target={target or '-'} | result={result} | details={details or '-'}\n"
    )
    with _write_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, op_type, target, permission, allowed):
    """Record a permission verification and its outcome."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"operation={op_type} permission={permission}",
    )
