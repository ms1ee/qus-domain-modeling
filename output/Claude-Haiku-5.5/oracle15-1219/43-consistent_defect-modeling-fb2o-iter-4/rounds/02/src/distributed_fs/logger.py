"""Operation and system logging to text files under logs/."""

import os
from datetime import datetime

from distributed_fs.config import LOGS_DIR, OPERATIONS_LOG_FILE, SYSTEM_LOG_FILE


def log_event(user, operation, target, permission, result, detail=""):
    """Append one log line to logs/system.log and logs/operations.log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    parts = [
        datetime.now().isoformat(timespec="seconds"),
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"permission={permission or '-'}",
        f"result={result}",
    ]
    if detail:
        parts.append(f"detail={detail}")
    line = " | ".join(parts) + "\n"
    for path in (SYSTEM_LOG_FILE, OPERATIONS_LOG_FILE):
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user, action, target, permission, granted):
    """Record a permission verification in the operation log."""
    log_event(
        user,
        "PERMISSION_CHECK",
        target,
        permission,
        "GRANTED" if granted else "DENIED",
        detail=f"action={action}",
    )
