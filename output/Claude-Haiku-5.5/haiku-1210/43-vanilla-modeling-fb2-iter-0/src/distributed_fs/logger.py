"""Operation logging to logs/operations.log."""

import datetime
import os
import threading

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_LOCK = threading.Lock()


def log_operation(user_id, operation, target=None, permission=None,
                  result="SUCCESS", detail=None):
    """Append one audit record to the operation log.

    Each line contains the time, user ID, operation type, target file,
    permission level, result and an optional detail string.
    """
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    fields = [
        timestamp,
        f"user={user_id or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"permission={permission or '-'}",
        f"result={result}",
    ]
    if detail:
        fields.append(f"detail={detail}")
    line = " | ".join(fields) + "\n"
    with _LOCK:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
