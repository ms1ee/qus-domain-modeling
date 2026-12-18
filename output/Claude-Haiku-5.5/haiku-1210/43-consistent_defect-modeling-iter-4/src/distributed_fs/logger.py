"""Operation logging to logs/system.log and logs/operations.log."""

import os
from datetime import datetime

from distributed_fs import settings


def log_event(user, operation, target, result, details=""):
    """Append one log line: time | user | operation | target | result | details."""
    timestamp = datetime.now().isoformat(timespec="seconds")
    parts = [
        timestamp,
        "user={}".format(user or "-"),
        "op={}".format(operation),
        "target={}".format(target or "-"),
        "result={}".format(result),
    ]
    if details:
        parts.append(details)
    line = " | ".join(parts) + "\n"
    try:
        os.makedirs(settings.LOGS_DIR, exist_ok=True)
        for path in (settings.SYSTEM_LOG_FILE, settings.OPERATIONS_LOG_FILE):
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass
