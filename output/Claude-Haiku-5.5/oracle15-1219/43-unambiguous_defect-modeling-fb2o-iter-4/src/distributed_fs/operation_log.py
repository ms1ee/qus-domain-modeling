"""Append-only operation log stored in logs/operations.log."""
import os
import time

from distributed_fs import paths


def log_operation(user, operation, target, permission_level, result):
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = "%s | user=%s | op=%s | target=%s | level=%s | result=%s\n" % (
        timestamp,
        user or "-",
        operation,
        target or "-",
        permission_level or "-",
        result,
    )
    try:
        with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass
