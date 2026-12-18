"""Operation audit log written to logs/operations.log."""
import os
from datetime import datetime

from distributed_fs import settings


def log_operation(user, operation, target="-", result="-", **details):
    """Append one audit line: time, user, operation type, target, result and details."""
    parts = [
        datetime.now().isoformat(timespec="seconds"),
        f"user={user or '-'}",
        f"op={operation}",
        f"target={target if target not in (None, '') else '-'}",
        f"result={result}",
    ]
    parts.extend(f"{key}={value}" for key, value in details.items())
    line = " | ".join(parts)
    try:
        os.makedirs(settings.LOGS_DIR, exist_ok=True)
        with open(settings.LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass
