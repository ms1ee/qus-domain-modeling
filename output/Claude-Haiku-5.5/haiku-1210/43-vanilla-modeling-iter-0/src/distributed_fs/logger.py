"""Operation log writer for logs/operations.log."""

import threading
import time

from distributed_fs import config

_log_lock = threading.Lock()


def log_operation(user, operation, target="-", result="-", **details):
    """Append one line to the operation log.

    Each entry contains a timestamp, user ID, operation type, target file,
    result and any extra details (for example permission level).
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    parts = [
        timestamp,
        f"user={user}",
        f"operation={operation}",
        f"target={target}",
        f"result={result}",
    ]
    for key, value in details.items():
        parts.append(f"{key}={value}")
    line = " | ".join(parts) + "\n"
    with _log_lock:
        os.makedirs(config.LOGS_DIR, exist_ok=True)
        with open(config.LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)


import os  # noqa: E402  (kept at module level for the os.makedirs call above)
