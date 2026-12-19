"""Operation logging to logs/system.log and logs/operations.log."""
import datetime
import os
import threading

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE

_LOCK = threading.Lock()


def _clean(value):
    return str(value).replace("\r", "\\r").replace("\n", "\\n")


def log_operation(user_id, operation, target, result, details=""):
    """Append one log entry: time, user, operation type, target, result, details."""
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    line = (
        f"{timestamp} | user={_clean(user_id or '-')} | op={_clean(operation)} | "
        f"target={_clean(target or '-')} | result={_clean(result)} | "
        f"details={_clean(details or '-')}\n"
    )
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _LOCK:
        for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)


def log_permission_check(user_id, operation, target, permission_level, allowed):
    """Record a permission verification (user, operation, target, level, result)."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation}; permission={permission_level}",
    )
