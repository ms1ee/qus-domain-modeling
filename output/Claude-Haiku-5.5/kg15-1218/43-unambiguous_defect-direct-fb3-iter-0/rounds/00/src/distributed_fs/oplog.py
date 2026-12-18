"""Operation log writer (logs/operations.log)."""
import os
import threading
import time

from distributed_fs import paths

_LOCK = threading.Lock()


def log(client_id, user_id, operation, target, result, details=""):
    """Append one operation record to the operation log.

    Each line contains: time, client id, user id, operation type, target file,
    result and details.
    """
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        stamp,
        f"client={client_id or '-'}",
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
        f"details={details or '-'}",
    ]
    line = " | ".join(fields).replace("\r", " ").replace("\n", " ") + "\n"
    with _LOCK:
        with open(paths.OPLOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
