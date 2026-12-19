"""Operation queue files kept in temp/ (queue_<file identifier>.json)."""

import datetime
import os
import uuid

from distributed_fs.config import QUEUE_PREFIX, TEMP_DIR, read_json, write_json
from distributed_fs.filelock import locked, safe_name

MAX_QUEUE_ENTRIES = 100


def queue_file_path(identifier):
    return os.path.join(TEMP_DIR, f"{QUEUE_PREFIX}{safe_name(identifier)}.json")


def _now():
    return datetime.datetime.now().isoformat(timespec="milliseconds")


def enqueue(identifier, client_id, operation, timeout):
    """Record a pending operation for a file. Returns the entry id."""
    entry_id = uuid.uuid4().hex
    entry = {
        "entry_id": entry_id,
        "client_id": client_id,
        "request_timestamp": _now(),
        "operation": operation,
        "status": "pending",
    }
    path = queue_file_path(identifier)
    with locked(f"queue_{identifier}", timeout, wait=timeout):
        data = read_json(path, {"file": identifier, "entries": []})
        entries = data.get("entries", [])
        entries.append(entry)
        data["entries"] = entries[-MAX_QUEUE_ENTRIES:]
        write_json(path, data)
    return entry_id


def complete_entry(identifier, entry_id, status, timeout):
    """Update the status of a queued operation. The queue file is kept."""
    path = queue_file_path(identifier)
    with locked(f"queue_{identifier}", timeout, wait=timeout):
        data = read_json(path, {"file": identifier, "entries": []})
        for entry in data.get("entries", []):
            if entry.get("entry_id") == entry_id:
                entry["status"] = status
                entry["finished_at"] = _now()
        write_json(path, data)
