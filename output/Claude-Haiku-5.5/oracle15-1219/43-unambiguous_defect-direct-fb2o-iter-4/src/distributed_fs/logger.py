"""Operation logging to logs/operations.log."""
import os
import time

from distributed_fs import config


def log_operation(user, op, target, result, detail=""):
    """Append one entry to the operation log.

    Each entry contains: time, user ID, operation type, target, result and optional detail.
    """
    os.makedirs(config.LOGS_DIR, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{stamp} | user={user or '-'} | op={op} | "
        f"target={target if target not in (None, '') else '-'} | result={result}"
    )
    if detail:
        line += " | detail=" + str(detail).replace("\n", "\\n")
    with open(config.LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
