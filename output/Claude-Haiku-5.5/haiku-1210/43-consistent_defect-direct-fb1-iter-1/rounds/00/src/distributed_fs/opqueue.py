"""Operation queue records stored in temp/queue_<filename>.json."""

import os
import time

from distributed_fs.errors import FileBusyError
from distributed_fs.fsutils import load_json, sanitize, save_json
from distributed_fs.locks import file_lock
from distributed_fs.paths import TEMP_DIR

MAX_QUEUE_RECORDS = 100


def queue_path(identifier):
    return os.path.join(TEMP_DIR, f"queue_{sanitize(identifier)}.json")


def record_operation(identifier, client_id, operation, username, stale_after=60.0):
    """Append an operation record (client, timestamp, operation, user) to the file's queue."""
    try:
        with file_lock(f"queue_{identifier}", timeout=5.0, stale_after=stale_after):
            path = queue_path(identifier)
            data = load_json(path, {"file": identifier, "queue": []})
            queue = data.get("queue", []) if isinstance(data, dict) else []
            if not isinstance(queue, list):
                queue = []
            queue.append({
                "client_id": client_id,
                "timestamp": time.time(),
                "operation": operation,
                "user": username,
            })
            save_json(path, {"file": identifier, "queue": queue[-MAX_QUEUE_RECORDS:]})
            return True
    except FileBusyError:
        return False
