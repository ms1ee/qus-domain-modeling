"""Operation queue files kept in temp/ to record and order operations."""

import datetime
import os
import time
import uuid

from distributed_fs.config import TEMP_DIR, read_json, write_json


def _queue_path(entry_id):
    return os.path.join(TEMP_DIR, f"queue_{entry_id}.json")


def enqueue_operation(client_id, operation_type, target_file, user_id):
    """Create a queue entry for an operation and return its id.

    Entries are not deleted after the operation completes.
    """
    now = time.time()
    entry_id = f"{int(now * 1000):013d}_{uuid.uuid4().hex[:8]}"
    entry = {
        "entry_id": entry_id,
        "client_id": client_id,
        "user_id": user_id,
        "operation_type": operation_type,
        "target_file": target_file,
        "request_timestamp": now,
        "request_time": datetime.datetime.fromtimestamp(now).isoformat(timespec="seconds"),
        "status": "PENDING",
    }
    write_json(_queue_path(entry_id), entry)
    return entry_id


def update_operation(entry_id, status):
    """Update the status of a queue entry (e.g. DONE or FAILED)."""
    path = _queue_path(entry_id)
    entry = read_json(path, None)
    if not isinstance(entry, dict):
        return
    entry["status"] = status
    entry["finished_time"] = time.time()
    write_json(path, entry)
