"""Append-only operation log stored in logs/operations.log."""
import os
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def record(user, operation, target, result, detail=""):
    """Append one log entry: time, user, operation, target, result and detail."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    parts = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if detail:
        parts.append(f"detail={detail}")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(" | ".join(parts) + "\n")
