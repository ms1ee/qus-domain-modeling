"""Append-only operation log stored in logs/operations.log."""

import os
import threading

from distributed_fs.common import LOGS_DIR, OPERATION_LOG, now_iso

_write_lock = threading.Lock()


def log_operation(user_id, client_id, operation, target, result, details=""):
    """Append one log line: time, user, client, operation, target, result and details."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    fields = [
        now_iso(),
        f"user={user_id or '-'}",
        f"client={client_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if details:
        fields.append(f"details={details}")
    line = " | ".join(fields) + "\n"
    with _write_lock:
        with open(OPERATION_LOG, "a", encoding="utf-8") as handle:
            handle.write(line)


def log_permission_check(user_id, client_id, action, target, level, allowed):
    """Record the outcome of a permission verification."""
    log_operation(
        user_id,
        client_id,
        "PERMISSION_CHECK",
        target,
        "GRANTED" if allowed else "DENIED",
        f"requested={action} level={level}",
    )
