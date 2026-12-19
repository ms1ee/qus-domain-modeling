"""Operation logging to logs/operations.log and logs/system.log."""

import os
import threading

from distributed_fs import paths
from distributed_fs.util import now_str

_write_lock = threading.Lock()


def log(user, operation, target, result, detail=""):
    """Append one log entry: time, user ID, operation type, target, result."""
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    line = (
        f"{now_str()} | user={user or '-'} | op={operation} "
        f"| target={target or '-'} | result={result}"
    )
    if detail:
        line += f" | {detail}"
    line += "\n"
    with _write_lock:
        for path in (paths.OPERATIONS_LOG, paths.SYSTEM_LOG):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)


def log_permission(user, operation, target, level, granted):
    """Record a permission verification result."""
    log(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"requested={operation} level={level}",
    )
