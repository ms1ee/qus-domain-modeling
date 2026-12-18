"""Operation log writer (logs/operations.log)."""
import os
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR


def log_operation(user, operation, target, result, details=""):
    """Append one entry to the operation log.

    Each line contains: time, user ID, operation type, target, result and details.
    """
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | details={details or '-'}\n"
    )
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass


def log_permission_check(user, operation, target, level, granted):
    """Record a permission verification in the operation log."""
    log_operation(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"operation={operation} permission={level}",
    )
