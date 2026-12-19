"""Operation logging to logs/system.log."""
import os
import threading
import time

from distributed_fs import config

_LOCK = threading.Lock()


def log_event(client_id, user, operation, target="-", result="OK", detail=""):
    """Append one log entry: time, client, user, operation, target, result."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        timestamp,
        "client={}".format(client_id),
        "user={}".format(user or "-"),
        "op={}".format(operation),
        "target={}".format(target or "-"),
        "result={}".format(result),
    ]
    if detail:
        fields.append("detail={}".format(detail))
    line = " | ".join(fields) + "\n"
    try:
        os.makedirs(config.LOGS_DIR, exist_ok=True)
        with _LOCK:
            with open(config.SYSTEM_LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass
