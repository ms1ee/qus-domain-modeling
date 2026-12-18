"""Operation logging to logs/operations.log."""

import os
import threading

from distributed_fs.common import LOG_FILE, LOGS_DIR, now_str

_LOCK = threading.Lock()


def log_operation(user_id, operation, target="-", result="-", details="-"):
    line = "{} | user={} | op={} | target={} | result={} | details={}\n".format(
        now_str(), user_id or "-", operation, target or "-", result or "-", details or "-")
    try:
        with _LOCK:
            os.makedirs(LOGS_DIR, exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(line)
    except OSError:
        pass


def log_permission_check(user_id, operation, target, permission, granted):
    log_operation(user_id, "PERMISSION_CHECK", target,
                  "GRANTED" if granted else "DENIED",
                  "operation={}; permission={}".format(operation, permission))
