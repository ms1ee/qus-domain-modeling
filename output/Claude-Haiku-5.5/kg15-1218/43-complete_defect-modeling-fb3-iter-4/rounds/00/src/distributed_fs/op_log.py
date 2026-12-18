"""Operation logging to logs/operations.log."""
import os
import time

from distributed_fs import paths


def now_text():
    """Return the current local time as 'YYYY-MM-DD HH:MM:SS'."""
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _clean(value):
    text = "-" if value is None or value == "" else str(value)
    return text.replace("\r", " ").replace("\n", " ")


def record(user_id, operation, target, permission, result):
    """Append one entry to the operation log."""
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    line = (
        f"[{now_text()}] user={_clean(user_id)} op={_clean(operation)} "
        f"target={_clean(target)} permission={_clean(permission)} "
        f"result={_clean(result)}"
    )
    with open(paths.OPERATION_LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
