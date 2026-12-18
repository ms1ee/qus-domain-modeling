"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs import config

_log_lock = threading.Lock()


def log_operation(user_id, operation, target, result, details=""):
    parts = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user_id}",
        f"op={operation}",
        f"target={target}",
        f"result={result}",
    ]
    if details:
        parts.append(details)
    line = " | ".join(parts) + "\n"
    os.makedirs(config.LOGS_DIR, exist_ok=True)
    with _log_lock:
        with open(config.LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)


def log_permission_check(user_id, client_id, operation, target, level, granted):
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"client={client_id} | request={operation} | permission={level}",
    )
