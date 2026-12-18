"""Append-only operation log stored in logs/operations.log."""
import os
import time

from distributed_fs.config import LOG_FILE


class OperationLogger:
    def __init__(self, path=LOG_FILE):
        self.path = path

    def log(self, user_id, operation, target="-", result="-", client_id="-", detail=""):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        line = "%s | user=%s | client=%s | op=%s | target=%s | result=%s | detail=%s\n" % (
            stamp,
            user_id or "-",
            client_id or "-",
            operation,
            target or "-",
            result or "-",
            detail or "-",
        )
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(line)
