"""Operation logging to logs/system.log and logs/operations.log."""

import datetime
import os
import threading

from distributed_fs import paths

_LOCK = threading.Lock()


def now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def log_operation(user_id, operation, target, result, permission_level="-", details=""):
    parts = [
        now_iso(),
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"permission={permission_level or '-'}",
        f"result={result}",
    ]
    if details:
        parts.append(details)
    line = " | ".join(parts) + "\n"
    try:
        os.makedirs(paths.LOGS_DIR, exist_ok=True)
        with _LOCK:
            for path in (paths.LOG_FILE, paths.OPERATIONS_LOG):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
