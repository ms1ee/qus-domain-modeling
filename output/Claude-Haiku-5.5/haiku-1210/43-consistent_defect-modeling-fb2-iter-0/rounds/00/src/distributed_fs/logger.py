"""Operation logging to logs/system.log and logs/operations.log."""
import os
import time

from distributed_fs.paths import LOGS_DIR

LOG_FILE_NAMES = ("system.log", "operations.log")


def log_operation(user_id, operation, target="-", permission="-",
                  verification="-", result="-"):
    """Append one log line: time, user, operation, target, permission,
    verification result and operation result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | operation={operation} | "
        f"target={target or '-'} | permission={permission or '-'} | "
        f"verification={verification or '-'} | result={result or '-'}\n"
    )
    for name in LOG_FILE_NAMES:
        with open(os.path.join(LOGS_DIR, name), "a", encoding="utf-8") as handle:
            handle.write(line)
