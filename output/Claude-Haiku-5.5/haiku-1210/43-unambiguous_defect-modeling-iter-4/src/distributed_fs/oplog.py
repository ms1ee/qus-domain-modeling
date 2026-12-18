"""Operation logging to logs/operations.log."""
import os
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target, permission, result):
    """Append one audit line describing an operation."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | client=client_{os.getpid()} | user={user_id or '-'} | "
        f"operation={operation} | target={target or '-'} | "
        f"permission={permission or '-'} | result={result}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
