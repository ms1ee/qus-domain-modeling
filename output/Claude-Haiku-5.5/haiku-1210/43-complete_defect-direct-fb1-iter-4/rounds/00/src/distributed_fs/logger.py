"""Operation log writer: logs/operations.log."""

import os
import time

from distributed_fs.paths import LOGS_DIR, OPERATION_LOG_FILE


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user, operation, target="-", result="SUCCESS", details="", client_id=None):
    """Append one entry to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    if client_id is None:
        client_id = os.getpid()
    fields = [
        f"time={time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"user={_clean(user or '-')}",
        f"client={_clean(client_id)}",
        f"op={_clean(operation)}",
        f"target={_clean(target)}",
        f"result={_clean(result)}",
        f"details={_clean(details)}",
    ]
    with open(OPERATION_LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(" | ".join(fields) + "\n")


def log_permission_check(user, operation, target, permission, granted, client_id=None):
    """Record a permission verification (user, operation, target, level, verdict)."""
    log_operation(
        user,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if granted else "DENIED",
        f"operation={operation} permission={permission}",
        client_id,
    )
