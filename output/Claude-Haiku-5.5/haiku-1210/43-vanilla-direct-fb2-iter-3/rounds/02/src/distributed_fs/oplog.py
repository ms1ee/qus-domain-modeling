"""Operation logging to logs/operations.log."""
import threading
import time

from distributed_fs.config import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user, client_id, operation, target, result, detail=""):
    """Append one audit line: time, user, client, operation, target, result."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    parts = [
        time.strftime("%Y-%m-%d %H:%M:%S"),
        f"user={user or '-'}",
        f"client={client_id if client_id is not None else '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    if detail:
        parts.append(detail)
    line = " | ".join(parts) + "\n"
    with _log_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
