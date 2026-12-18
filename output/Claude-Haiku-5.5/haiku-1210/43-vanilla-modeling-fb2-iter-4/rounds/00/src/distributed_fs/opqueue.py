"""Operation queue files stored in temp/queue_<filename>.json."""
import os
from datetime import datetime

from distributed_fs.config import read_json, write_json_atomic
from distributed_fs.paths import TEMP_DIR


def queue_path(filename):
    """Return the queue file path for a target file."""
    return os.path.join(TEMP_DIR, f"queue_{filename}.json")


def read_queue(filename):
    """Return all queue entries recorded for a target file."""
    entries = read_json(queue_path(filename), [])
    return entries if isinstance(entries, list) else []


def enqueue(filename, client_id, operation):
    """Append a running operation to the queue; return its index."""
    entries = read_queue(filename)
    entries.append({
        "client_id": client_id,
        "request_timestamp": datetime.now().isoformat(timespec="seconds"),
        "operation_type": operation,
        "status": "running",
    })
    write_json_atomic(queue_path(filename), entries)
    return len(entries) - 1


def complete(filename, index, status="completed"):
    """Update the status of a queue entry. Queue files remain in temp/."""
    entries = read_queue(filename)
    if 0 <= index < len(entries):
        entries[index]["status"] = status
        write_json_atomic(queue_path(filename), entries)
