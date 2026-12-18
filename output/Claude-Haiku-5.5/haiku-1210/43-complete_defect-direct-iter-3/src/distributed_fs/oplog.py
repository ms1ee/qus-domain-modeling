"""Operation audit log written to logs/operations.log."""

import datetime
import os

from distributed_fs import settings


def log_operation(user, operation, target, result, detail=""):
    """Append one line describing an operation.

    Format: time | user=... | op=... | target=... | result=... | detail=...
    """
    os.makedirs(settings.LOGS_DIR, exist_ok=True)
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    line = "%s | user=%s | op=%s | target=%s | result=%s | detail=%s\n" % (
        stamp,
        user or "-",
        operation,
        target or "-",
        result,
        detail or "-",
    )
    with open(settings.OPERATION_LOG, "a", encoding="utf-8") as handle:
        handle.write(line)
