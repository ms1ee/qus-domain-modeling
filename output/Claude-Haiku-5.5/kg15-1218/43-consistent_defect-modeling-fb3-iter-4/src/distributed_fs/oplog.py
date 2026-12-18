"""Operation logging to logs/system.log and logs/operations.log."""
import os
import threading
from datetime import datetime

from distributed_fs import paths

_write_lock = threading.Lock()


def log_entry(user_id, operation_type, target_file="-", permission_level="-", result="-"):
    """Append one log line to both log files.

    Each line records time, user ID, operation type, target file,
    permission level and result.
    """
    timestamp = datetime.now().isoformat(timespec="seconds")
    line = (
        f"{timestamp} | user={user_id or '-'} | op={operation_type} | "
        f"target={target_file or '-'} | permission={permission_level or '-'} | "
        f"result={result}\n"
    )
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    with _write_lock:
        for path in (paths.SYSTEM_LOG, paths.OPERATIONS_LOG):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
