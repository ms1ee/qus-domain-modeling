"""Operation log writer (logs/operations.log)."""
import os
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def _clean(value):
    if value is None or value == "":
        text = "-"
    else:
        text = str(value)
    return text.replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation, target, result, detail=""):
    """Append one entry to the operation log.

    Each entry contains: time, user ID, operation type, target, result and detail.
    """
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = " | ".join(
        [
            timestamp,
            f"user={_clean(user_id)}",
            f"op={_clean(operation)}",
            f"target={_clean(target)}",
            f"result={_clean(result)}",
            f"detail={_clean(detail)}",
        ]
    )
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
