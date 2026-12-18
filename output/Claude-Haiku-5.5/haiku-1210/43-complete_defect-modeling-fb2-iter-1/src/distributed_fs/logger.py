"""Operation log writer (logs/operations.log)."""

import os
import threading
from datetime import datetime

from distributed_fs.common import LOG_FILE, LOGS_DIR

_log_lock = threading.Lock()


def log_operation(user_id, operation_type, target_file=None, permission_level=None,
                  result="", client_id=None, detail=None):
    """Append one entry describing an operation to the operation log."""
    fields = [
        f"time={datetime.now().isoformat(timespec='seconds')}",
        f"user={user_id or '-'}",
        f"client={client_id or '-'}",
        f"op={operation_type}",
        f"target={target_file or '-'}",
        f"permission={permission_level or '-'}",
        f"result={result or '-'}",
    ]
    if detail:
        fields.append(f"detail={detail}")
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        with _log_lock:
            with open(LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(line)
    except OSError:
        pass
