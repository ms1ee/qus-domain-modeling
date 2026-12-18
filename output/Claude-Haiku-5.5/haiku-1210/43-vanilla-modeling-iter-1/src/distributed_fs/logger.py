"""Operation logging to logs/operations.log."""

import datetime
import os

from distributed_fs.settings import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target, result, level=None):
    """Append one line describing an operation to the operation log."""
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    parts = [
        timestamp,
        f"user={user_id}",
        f"op={operation}",
        f"target={target}",
    ]
    if level is not None:
        parts.append(f"level={level}")
    parts.append(f"result={result}")
    os.makedirs(LOGS_DIR, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(" | ".join(parts) + "\n")


def log_permission_check(user_id, operation, target, level, granted):
    """Record a permission verification result."""
    verdict = "GRANTED" if granted else "DENIED"
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        f"{verdict} (operation={operation})",
        level=level,
    )
