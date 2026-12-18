"""Operation queue records stored as files in temp/.

Each operation creates a record file named queue_<file_id>_<time_ns>_<client>.json
that stays in temp/ after the operation completes.
"""

import os
import time

from distributed_fs.config import TEMP_DIR, load_json, save_json


def enqueue(file_id, client_id, operation, username):
    """Record a pending operation request. Returns the record file path."""
    os.makedirs(TEMP_DIR, exist_ok=True)
    stamp = time.time_ns()
    path = os.path.join(TEMP_DIR, f"queue_{file_id}_{stamp}_{client_id}.json")
    record = {
        "client_id": client_id,
        "timestamp": time.time(),
        "operation": operation,
        "user": username,
        "file": file_id,
        "status": "pending",
    }
    save_json(path, record)
    return path


def complete(path, status="completed"):
    """Update the status of a queue record."""
    record = load_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = status
    save_json(path, record)
