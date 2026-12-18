"""Operation logging to logs/operations.log."""
import os
from datetime import datetime

from distributed_fs.paths import LOG_FILE, LOGS_DIR


def log_event(user_id, operation, target_file="-", result="-", verification="-",
              level="-", details="-"):
    """Append one operation record to the operation log file."""
    timestamp = datetime.now().isoformat(timespec="seconds")
    line = (
        f"{timestamp} | user={user_id} | operation={operation} | target={target_file} "
        f"| result={result} | verification={verification} | level={level} | details={details}"
    )
    os.makedirs(LOGS_DIR, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
