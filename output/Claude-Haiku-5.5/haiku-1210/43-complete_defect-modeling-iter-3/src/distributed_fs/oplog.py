"""Operation log writer (logs/operations.log)."""

import os
import threading
from datetime import datetime

from distributed_fs.paths import LOG_FILE, LOGS_DIR

_write_lock = threading.Lock()


def _clean(value):
    return str(value).replace("\r", " ").replace("\n", " ")


def log_operation(user_id, operation_type, target_file, permission_level="-",
                  verification="-", result="-", detail=""):
    """Append one entry to the operation log."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        "user={}".format(_clean(user_id)),
        "op={}".format(_clean(operation_type)),
        "target={}".format(_clean(target_file)),
        "permission={}".format(_clean(permission_level)),
        "verification={}".format(_clean(verification)),
        "result={}".format(_clean(result)),
    ]
    if detail:
        fields.append("detail={}".format(_clean(detail)))
    line = " | ".join(fields) + "\n"
    os.makedirs(LOGS_DIR, exist_ok=True)
    with _write_lock:
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
