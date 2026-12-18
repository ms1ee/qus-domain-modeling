"""Operation queue files (temp/queue_<filename>.json).

Every file operation appends an entry recording the client ID, request
timestamp, operation type and status. Entries remain after completion.
"""

import datetime
import os
import uuid

from distributed_fs.locks import FileLock
from distributed_fs.settings import TEMP_DIR, read_json, write_json_atomic

MAX_QUEUE_ENTRIES = 100


def queue_path(file_name):
    return os.path.join(TEMP_DIR, f"queue_{file_name}.json")


def _update(file_name, mutate):
    lock = FileLock(f"queue_{file_name}")
    if not lock.acquire():
        return None
    try:
        entries = read_json(queue_path(file_name), [])
        if not isinstance(entries, list):
            entries = []
        result = mutate(entries)
        entries = entries[-MAX_QUEUE_ENTRIES:]
        write_json_atomic(queue_path(file_name), entries)
        return result
    finally:
        lock.release()


def enqueue(file_name, client_id, operation):
    """Record a pending operation. Returns the entry id."""
    entry = {
        "entry_id": uuid.uuid4().hex,
        "client_id": client_id,
        "request_timestamp": datetime.datetime.now().isoformat(timespec="milliseconds"),
        "operation": operation,
        "status": "pending",
    }

    def mutate(entries):
        entries.append(entry)
        return entry["entry_id"]

    return _update(file_name, mutate)


def complete_entry(file_name, entry_id, status="completed"):
    """Mark a previously enqueued operation as finished."""
    if entry_id is None:
        return

    def mutate(entries):
        for entry in entries:
            if entry.get("entry_id") == entry_id:
                entry["status"] = status

    _update(file_name, mutate)
