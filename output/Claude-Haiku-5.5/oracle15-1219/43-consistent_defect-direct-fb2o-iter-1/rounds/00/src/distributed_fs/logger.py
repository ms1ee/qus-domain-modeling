"""Operation and system logging to the logs/ directory."""
import datetime
import os
import threading

from distributed_fs.paths import LOGS_DIR

OPERATIONS_LOG = os.path.join(LOGS_DIR, "operations.log")
SYSTEM_LOG = os.path.join(LOGS_DIR, "system.log")
_write_lock = threading.Lock()


def log_event(user, operation, target, result, **fields):
    """Append one log entry to operations.log and system.log.

    Each entry contains the time, user ID, operation type, target file, result
    and any extra key=value fields (e.g. permission level).
    """
    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    parts = [
        timestamp,
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target or '-'}",
        f"result={result}",
    ]
    for key, value in fields.items():
        parts.append(f"{key}={value}")
    line = " | ".join(parts) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _write_lock:
            for path in (OPERATIONS_LOG, SYSTEM_LOG):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(line)
    except OSError:
        pass
