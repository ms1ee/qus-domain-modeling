"""Operation log writer (logs/operations.log)."""

import os
import threading

from distributed_fs import settings
from distributed_fs.settings import now_iso

_lock = threading.Lock()


def _clean(value):
    if value is None:
        return "-"
    return str(value).replace("\r", " ").replace("\n", " ") or "-"


def log_operation(user_id, operation, target="-", permission="-", result="-", detail="-"):
    """Append one entry: time | user | operation | target | permission | result | detail."""
    fields = [now_iso(), _clean(user_id), _clean(operation), _clean(target),
              _clean(permission), _clean(result), _clean(detail)]
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(settings.LOGS_DIR, exist_ok=True)
        with _lock:
            with open(settings.LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(line)
    except OSError:
        pass
