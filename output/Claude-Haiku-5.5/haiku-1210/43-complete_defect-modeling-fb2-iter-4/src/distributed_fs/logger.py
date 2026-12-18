"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs.settings import LOGS_DIR, OPERATION_LOG_FILE

_log_lock = threading.Lock()


def log_operation(user_id, operation, target_file="-", result="-",
                  permission_level="-", verification="-"):
    """Append one log entry: time | user | operation | target | permission | verification | result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        f"user={user_id or '-'}",
        f"operation={operation}",
        f"target={target_file or '-'}",
        f"permission={permission_level or '-'}",
        f"verification={verification or '-'}",
        f"result={result or '-'}",
    ]
    line = " | ".join(fields) + "\n"
    with _log_lock:
        with open(OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, operation, target_file, permission_level, allowed):
    """Record the outcome of a permission verification."""
    log_operation(
        user_id,
        f"PERMISSION_CHECK({operation})",
        target_file,
        "GRANTED" if allowed else "DENIED",
        permission_level,
        "PASS" if allowed else "FAIL",
    )
