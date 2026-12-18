"""Operation logging to logs/operations.log."""
import os
import threading
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user_id, operation, target, result, detail=""):
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | detail={detail or '-'}\n"
    )
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, operation, target, level, allowed):
    verdict = "ALLOWED" if allowed else "DENIED"
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        verdict,
        f"operation={operation} permission_level={level} verdict={verdict}",
    )
