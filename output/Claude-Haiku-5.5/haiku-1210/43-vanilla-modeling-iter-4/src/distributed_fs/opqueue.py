"""Operation queue files (temp/queue_<file>.json). They remain after completion."""
import os
import re
import time

from .constants import TEMP_DIR
from .filelock import FileLock
from .jsonstore import load_json, save_json

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


def queue_path(file_id):
    return os.path.join(TEMP_DIR, "queue_" + _UNSAFE_CHARS.sub("_", file_id) + ".json")


def _load(file_id):
    data = load_json(queue_path(file_id), {"file": file_id, "entries": []})
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        data = {"file": file_id, "entries": []}
    return data


def enqueue(file_id, client_id, operation):
    """Append a queued operation request. Returns the entry id."""
    entry_id = f"{time.time_ns()}-{client_id}"
    with FileLock(f"queue_{file_id}"):
        data = _load(file_id)
        data["entries"].append({
            "entry_id": entry_id,
            "client_id": client_id,
            "request_timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "status": "queued",
        })
        save_json(queue_path(file_id), data)
    return entry_id


def update(file_id, entry_id, status):
    """Update the status of a queue entry (completed / failed)."""
    with FileLock(f"queue_{file_id}"):
        data = _load(file_id)
        for entry in data["entries"]:
            if entry.get("entry_id") == entry_id:
                entry["status"] = status
                break
        save_json(queue_path(file_id), data)
