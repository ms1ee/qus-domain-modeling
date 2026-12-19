"""Operation queue files (temp/queue_<file>.json) that record pending and finished operations."""
import datetime
import os
import time

from distributed_fs.jsonio import read_json, write_json_atomic
from distributed_fs.locks import FileLock, sanitize_name
from distributed_fs.paths import TEMP_DIR


def queue_path(file_id):
    """Return the path of the operation queue file of a file."""
    return os.path.join(TEMP_DIR, f"queue_{sanitize_name(file_id)}.json")


def _lock_name(file_id):
    return f"queue_{file_id}"


def enqueue(file_id, client_id, user, operation):
    """Record a new pending operation and return its entry ID."""
    with FileLock(_lock_name(file_id), exclusive=True, timeout=5.0):
        path = queue_path(file_id)
        data = read_json(path, {"file": file_id, "entries": []})
        entries = data.setdefault("entries", [])
        entry_id = entries[-1]["id"] + 1 if entries else 1
        entries.append({
            "id": entry_id,
            "client_id": client_id,
            "user": user,
            "operation": operation,
            "timestamp": time.time(),
            "requested_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "status": "pending",
        })
        write_json_atomic(path, data)
        return entry_id


def set_status(file_id, entry_id, status):
    """Update the status of a queue entry (for example to done or failed)."""
    with FileLock(_lock_name(file_id), exclusive=True, timeout=5.0):
        path = queue_path(file_id)
        data = read_json(path, {"file": file_id, "entries": []})
        for entry in data.get("entries", []):
            if entry.get("id") == entry_id:
                entry["status"] = status
                break
        write_json_atomic(path, data)
