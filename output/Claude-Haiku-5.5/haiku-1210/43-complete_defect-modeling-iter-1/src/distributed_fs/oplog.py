"""Operation log written to logs/operations.log."""

import datetime
import os
import threading

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG

_LOCK = threading.Lock()


def log_operation(user_id, operation_type, target_file, result, details=""):
    """Append one entry: time, user, operation, target, result and details."""
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    details_text = str(details or "-").replace("\n", " ")
    line = (f"{timestamp} | user={user_id or '-'} | operation={operation_type} | "
            f"target={target_file or '-'} | result={result} | details={details_text}\n")
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(OPERATIONS_LOG, "a", encoding="utf-8") as handle:
            handle.write(line)
