"""Operation and system logging to logs/operations.log and logs/system.log."""
import os
import threading
import time

from distributed_fs.paths import LOGS_DIR, OPERATIONS_LOG, SYSTEM_LOG

_LOCK = threading.Lock()


def log_event(user_id, operation, target, result, permission=None, verified=None):
    """Append one log entry describing an operation.

    Entries contain time, user ID, operation type, target, result and,
    when relevant, the permission level and the verification outcome.
    """
    fields = [
        f"time={time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"user={user_id or '-'}",
        f"operation={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if permission is not None:
        fields.append(f"permission={permission}")
    if verified is not None:
        fields.append("verification=PASS" if verified else "verification=FAIL")
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _LOCK:
            for path in (OPERATIONS_LOG, SYSTEM_LOG):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
