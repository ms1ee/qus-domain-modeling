"""Append-only operation log stored in logs/operations.log."""
import datetime
import os
import threading

from distributed_fs import paths

_log_lock = threading.Lock()


def _field(value):
    """Normalize a log field to a single line without empty values."""
    if value is None or value == "":
        return "-"
    return " ".join(str(value).split())


def log_operation(user_id, operation, target, permission, result, verification="N/A"):
    """Record one operation.

    Each line contains: time, user ID, operation type, target file,
    permission level, permission verification result and operation result.
    """
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_field(user_id)} | op={_field(operation)} | "
        f"target={_field(target)} | permission={_field(permission)} | "
        f"verification={_field(verification)} | result={_field(result)}\n"
    )
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    with _log_lock:
        with open(paths.OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
