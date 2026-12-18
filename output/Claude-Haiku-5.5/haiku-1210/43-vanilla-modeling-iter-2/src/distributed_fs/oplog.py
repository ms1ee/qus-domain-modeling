"""Operation log writer (logs/operations.log)."""
import os
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target="-", permission="-", verification="-", result="-"):
    """Append one entry to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | operation={operation} | target={target} | "
        f"permission={permission} | verification={verification} | result={result}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
