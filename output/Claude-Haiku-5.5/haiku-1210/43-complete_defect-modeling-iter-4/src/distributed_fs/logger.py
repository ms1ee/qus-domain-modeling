"""Operation log writer (logs/operations.log)."""
import os
import time

from .paths import LOG_FILE, LOGS_DIR


def log_operation(user_id, operation_type, target_file="-", result="-",
                  permission_level="-", verification_result="-"):
    """Append one entry to the operation log."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation_type} | "
        f"target={target_file or '-'} | result={result} | "
        f"permission={permission_level or '-'} | verification={verification_result or '-'}\n"
    )
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
