"""Operation log written to logs/operations.log."""
import os
import time

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target=None, permission_level=None, result="SUCCESS"):
    """Append one entry: time, user ID, operation type, target, permission level and result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | target={target or '-'} | "
        f"permission={permission_level or '-'} | result={result}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
