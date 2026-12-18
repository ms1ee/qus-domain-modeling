"""Operation queue records stored as temp/queue_<file_id>.json.

Queue files remain in temp/ after an operation completes.
"""

import datetime
import os
import uuid

from distributed_fs.filelock import update_json
from distributed_fs.paths import TEMP_DIR

MAX_QUEUE_ENTRIES = 100


def queue_path(file_id):
    return os.path.join(TEMP_DIR, f"queue_{file_id}.json")


def enqueue_operation(file_id, client_id, operation):
    """Record a new pending operation and return its entry id."""
    entry_id = uuid.uuid4().hex
    record = {
        "id": entry_id,
        "client_id": client_id,
        "timestamp": datetime.datetime.now().isoformat(timespec="milliseconds"),
        "operation": operation,
        "status": "pending",
    }

    def mutate(data):
        data.append(record)
        del data[:-MAX_QUEUE_ENTRIES]

    update_json(queue_path(file_id), [], mutate, lock_name=f"queue_{file_id}")
    return entry_id


def complete_operation(file_id, entry_id, status):
    """Update the status of a queued operation."""
    def mutate(data):
        for item in data:
            if item.get("id") == entry_id:
                item["status"] = status
                item["finished"] = datetime.datetime.now().isoformat(timespec="milliseconds")

    update_json(queue_path(file_id), [], mutate, lock_name=f"queue_{file_id}")
