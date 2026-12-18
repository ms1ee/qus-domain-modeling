"""Operation log writer (logs/operations.log)."""

import os
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR


def _clean(value):
    if value is None:
        return "-"
    text = str(value)
    return text.replace("\n", " ").replace("\r", " ").replace("|", "/") or "-"


def log_operation(operation, user=None, target=None, result=None, detail=None, client_id=None):
    """Append one line to the operation log.

    Each line contains time, user, client, operation type, target file,
    result and details.
    """
    try:
        cid = client_id if client_id is not None else os.getpid()
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        line = " | ".join([
            timestamp,
            f"user={_clean(user)}",
            f"client={_clean(cid)}",
            f"op={_clean(operation)}",
            f"target={_clean(target)}",
            f"result={_clean(result)}",
            f"detail={_clean(detail)}",
        ]) + "\n"
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass
