"""Operation logging to logs/operations.log."""

import threading
import time

from distributed_fs import paths

_log_lock = threading.Lock()


def log_operation(user="-", operation="-", target="-", result="-",
                  client_id="-", permission="-", detail="-"):
    """Append one entry to the operation log.

    Each entry contains the time, client ID, user ID, operation type, target
    file, permission level, result and extra detail.
    """
    import os

    os.makedirs(paths.LOGS_DIR, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        f"time={stamp}",
        f"client={client_id}",
        f"user={user}",
        f"op={operation}",
        f"file={target}",
        f"permission={permission}",
        f"result={result}",
        f"detail={detail}",
    ]
    line = " | ".join(str(f).replace("\n", " ").replace("\r", " ") for f in fields)
    with _log_lock:
        with open(paths.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
