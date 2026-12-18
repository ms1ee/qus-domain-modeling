"""Operation logging to logs/operations.log."""
import datetime
import os
import threading

from distributed_fs import paths

_LOCK = threading.Lock()


def log_operation(user_id, operation, target="-", result="SUCCESS", detail="-"):
    """Append one operation record to the operation log."""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user_id={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | result={result} | detail={str(detail or '-').replace(chr(10), ' ')}\n"
    )
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    with _LOCK:
        with open(paths.OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, operation, target, level, granted):
    """Record a permission verification result."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"op={operation}; permission={level}; verified={granted}",
    )
