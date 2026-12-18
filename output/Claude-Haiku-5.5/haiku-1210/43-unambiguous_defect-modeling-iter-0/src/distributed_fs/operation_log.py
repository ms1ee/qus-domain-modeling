"""Text operation log written to logs/operations.log."""
import datetime
import os

from distributed_fs import paths


def _append(line):
    try:
        os.makedirs(paths.LOGS_DIR, exist_ok=True)
        with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass


def log_operation(user_id, operation, target, result, permission_level=None, verification=None):
    """Append one operation record to the log."""
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    fields = [
        f"time={timestamp}",
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
        f"permission={permission_level or '-'}",
        f"verification={verification or '-'}",
    ]
    _append(" | ".join(fields))


def log_permission_check(user_id, operation, target, permission_level, granted):
    """Record the outcome of a permission verification."""
    log_operation(
        user_id,
        "PERMISSION_CHECK",
        target,
        f"REQUEST={operation.upper()}",
        permission_level,
        "GRANTED" if granted else "DENIED",
    )
