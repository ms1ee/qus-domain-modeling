"""Operation log writer (logs/operations.log)."""
import os
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target, result, permission="-", verification="-"):
    """Append one line describing an operation to the shared operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    line = (
        f"{time.strftime('%Y-%m-%d %H:%M:%S')} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | result={result} | permission={permission or '-'} | "
        f"verification={verification or '-'}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(line)
