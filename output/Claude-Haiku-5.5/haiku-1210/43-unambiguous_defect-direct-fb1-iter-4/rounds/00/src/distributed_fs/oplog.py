"""Operation logging to logs/operations.log."""
import threading
import time

from distributed_fs import paths

_lock = threading.Lock()


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", "\\n")


def log_operation(user_id, operation, target="-", result="SUCCESS", details=""):
    """Append one line to the operation log."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id or '-')} | operation={_clean(operation)} | "
        f"target={_clean(target or '-')} | result={_clean(result)} | details={_clean(details)}\n"
    )
    with _lock:
        import os
        os.makedirs(paths.LOGS_DIR, exist_ok=True)
        with open(paths.OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, operation, target, permission, granted):
    """Record the result of a permission verification."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"requested={operation} permission={permission}",
    )
