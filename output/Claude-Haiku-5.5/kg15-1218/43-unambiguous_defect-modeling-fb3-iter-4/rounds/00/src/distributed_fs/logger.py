"""Operation log writer (logs/operations.log)."""
import os
import time

from distributed_fs.paths import LOGS_DIR, OPERATION_LOG


def _clean(value):
    text = "-" if value is None or value == "" else str(value)
    return text.replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target, result, detail=""):
    """Append one entry: time, user ID, operation type, target file, result and detail."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id)} | op={_clean(operation)} | "
        f"target={_clean(target)} | result={_clean(result)} | detail={_clean(detail)}\n"
    )
    with open(OPERATION_LOG, "a", encoding="utf-8") as handle:
        handle.write(line)
