"""Operation logging into logs/operations.log."""

import os
import threading
from datetime import datetime

from distributed_fs.settings import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def _clean(value):
    text = str(value) if value is not None else "-"
    return text.replace("\r", " ").replace("\n", " ") or "-"


def log_operation(user_id, operation, target="-", result="SUCCESS", details=""):
    """Append one log entry: time, user ID, operation, target, result, details."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={_clean(user_id)} | op={_clean(operation)} | "
        f"target={_clean(target)} | result={_clean(result)} | details={_clean(details)}\n"
    )
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, operation, target, permission, allowed):
    """Record a permission verification result."""
    verdict = "PASS" if allowed else "FAIL"
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"operation={operation} permission={permission} verification={verdict}",
    )
