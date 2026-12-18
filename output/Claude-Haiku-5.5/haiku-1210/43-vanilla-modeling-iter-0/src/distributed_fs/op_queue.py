"""Operation queue files in temp/ (queue_<file_id>.json).

Queue files record client ID, request timestamp and operation type. They are
kept in temp/ after the operation completes.
"""

import os
import time

from distributed_fs import config
from distributed_fs.config import read_json, write_json
from distributed_fs.filelock import locked

MAX_QUEUE_ENTRIES = 100


def queue_path(file_id):
    """Return the queue file path for a file identifier."""
    return os.path.join(config.TEMP_DIR, f"queue_{file_id}.json")


def enqueue(file_id, client_id, operation_type):
    """Append a request record to the operation queue of a file."""
    entry = {
        "client_id": client_id,
        "request_timestamp": time.time(),
        "operation_type": operation_type,
        "file_path": file_id,
    }
    with locked(f"queue_{file_id}_mutex", timeout=config.OPERATION_TIMEOUT,
                wait=5, busy_message="System is busy, please retry later."):
        path = queue_path(file_id)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append(entry)
        entries = entries[-MAX_QUEUE_ENTRIES:]
        write_json(path, entries)
    return entry
