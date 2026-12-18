"""Operation log writer (logs/operations.log)."""

import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPLOG_PATH

_LOCK = threading.Lock()


def _clean(value):
    text = "-" if value in (None, "") else str(value)
    return text.replace("\r", " ").replace("\n", " ")


def log_event(user, operation, target="-", result="SUCCESS", detail="-"):
    """Append one log entry: time, pid, user, operation, target, result, detail."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = " | ".join([
        f"time={stamp}",
        f"pid={os.getpid()}",
        f"user={_clean(user)}",
        f"operation={_clean(operation)}",
        f"target={_clean(target)}",
        f"result={_clean(result)}",
        f"detail={_clean(detail)}",
    ]) + "\n"
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _LOCK:
        with open(OPLOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user, operation, target, level, allowed):
    """Record the outcome of a permission verification."""
    log_event(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"requested={operation}; permission={level}",
    )
