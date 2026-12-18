"""Operation log writer for logs/operations.log."""

import datetime
import os

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def _clean(value):
    if value is None or value == "":
        text = "-"
    else:
        text = str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "/")


def log_operation(user_id, operation, target_file="-", permission_level="-", result="-"):
    """Append one entry: time, user ID, operation, target file, permission level, result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    fields = [
        f"time={timestamp}",
        f"user={_clean(user_id)}",
        f"operation={_clean(operation)}",
        f"target={_clean(target_file)}",
        f"permission={_clean(permission_level)}",
        f"result={_clean(result)}",
    ]
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(" | ".join(fields) + "\n")
