"""Operation log writer (logs/operations.log)."""
import os

from distributed_fs.config import LOGS_DIR, OPERATION_LOG_FILE
from distributed_fs.utils import now_str


def log_operation(user_id, operation, target="-", result="-", permission="-"):
    """Append one entry: time, user ID, operation, target file, permission, result."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    line = (f"{now_str()} | user={user_id} | op={operation} | target={target} | "
            f"permission={permission} | result={str(result).replace(chr(10), ' ')}\n")
    with open(OPERATION_LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(line)
