"""Operation log written to logs/operations.log."""
import os
import threading
import time

from distributed_fs import paths

_mutex = threading.Lock()


def log(user, operation, target, result, detail=""):
    """Append one entry: time | user | operation | target | result | detail."""
    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = (
        f"{stamp} | user={user or '-'} | op={operation} | target={target or '-'} "
        f"| result={result} | detail={detail or '-'}\n"
    )
    with _mutex:
        with open(paths.LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line)
