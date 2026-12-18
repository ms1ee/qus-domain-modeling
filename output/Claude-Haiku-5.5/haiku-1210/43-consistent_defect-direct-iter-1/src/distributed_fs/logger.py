"""Operation logging to logs/operations.log."""
import os
import time

from distributed_fs.paths import LOGS_DIR, LOG_FILE


def log_operation(user, operation, target, result, permission=None, detail=None):
    """Append one log entry describing an operation."""
    fields = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user or '-'}",
        f"pid={os.getpid()}",
        f"op={operation}",
        f"target={target or '-'}",
    ]
    if permission is not None:
        fields.append(f"permission={permission}")
    fields.append(f"result={result}")
    if detail:
        fields.append("detail=" + str(detail).replace("\n", " "))
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass
