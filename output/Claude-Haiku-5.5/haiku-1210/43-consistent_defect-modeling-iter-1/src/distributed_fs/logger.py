"""Operation logging to logs/system.log."""
import os
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR


def log_event(user_id, operation, target, result, permission_level=None):
    """Append one log line: time | user | operation | target | permission | result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation} | "
        f"target={target or '-'} | permission={permission_level or '-'} | "
        f"result={result}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
