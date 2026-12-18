"""Operation logging to logs/operations.log."""

import os
import threading
import time

from distributed_fs import settings

_LOCK = threading.Lock()


def _clean(value):
    text = "-" if value is None or value == "" else str(value)
    return text.replace("\n", " ").replace("\r", " ")


def log_operation(user, operation, target, result, permission=None, detail=None):
    """Append one audit line describing an operation."""
    parts = [
        f"time={time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"user={_clean(user)}",
        f"op={_clean(operation)}",
        f"target={_clean(target)}",
    ]
    if permission is not None:
        parts.append(f"permission={_clean(permission)}")
    parts.append(f"result={_clean(result)}")
    if detail:
        parts.append(f"detail={_clean(detail)}")
    line = " | ".join(parts) + "\n"

    with _LOCK:
        os.makedirs(settings.LOGS_DIR, exist_ok=True)
        with open(settings.OPERATION_LOG, "a", encoding="utf-8") as handle:
            handle.write(line)
