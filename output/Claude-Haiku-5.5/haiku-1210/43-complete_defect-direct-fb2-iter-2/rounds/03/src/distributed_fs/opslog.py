"""Operation logging to logs/operations.log."""
import os
import time

from .paths import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation, target, result, details=""):
    """Append one audit line describing an operation."""
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        line = (f"{timestamp} | user={user_id} | op={operation} | "
                f"target={target} | result={result}")
        if details:
            line += f" | {details}"
        line = line.replace("\n", " ").replace("\r", " ")
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass
