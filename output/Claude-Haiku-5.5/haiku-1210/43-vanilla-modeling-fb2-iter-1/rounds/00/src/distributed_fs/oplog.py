"""Operation log writer (logs/operations.log)."""
import os

from distributed_fs.config import LOG_FILE, LOGS_DIR, now_iso
from distributed_fs.filelock import FileLock


def log_operation(user_id, operation_type, target_file="-",
                  permission_level="-", verification="-", result="-"):
    """Append one entry to the operation log."""
    line = (
        f"{now_iso()} | user={user_id} | op={operation_type} | "
        f"target={target_file} | permission={permission_level} | "
        f"verification={verification} | result={result}\n"
    )
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with FileLock("operations_log"):
            with open(LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass
