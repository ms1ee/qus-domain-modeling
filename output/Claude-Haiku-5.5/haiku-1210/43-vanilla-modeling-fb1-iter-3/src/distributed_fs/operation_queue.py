"""Operation queue files in temp/ (queue_<file>.json). Entries stay after completion."""

import datetime
import os
import uuid

from distributed_fs.config import TEMP_DIR, load_json, safe_name, save_json
from distributed_fs.errors import DFSError
from distributed_fs.locking import ResourceLock


def queue_file_path(file_id):
    return os.path.join(TEMP_DIR, f"queue_{safe_name(file_id)}.json")


def _update(file_id, client_id, timeout, action):
    lock = ResourceLock(f"queue_{file_id}", client_id, timeout)
    if not lock.acquire(wait=5.0):
        raise DFSError("Operation queue is busy, please retry later.")
    try:
        path = queue_file_path(file_id)
        entries = load_json(path, [])
        if not isinstance(entries, list):
            entries = []
        result = action(entries)
        save_json(path, entries)
        return result
    finally:
        lock.release()


def enqueue_request(file_id, client_id, user_id, operation, timeout):
    request_id = uuid.uuid4().hex
    entry = {
        "request_id": request_id,
        "client_id": client_id,
        "user_id": user_id,
        "operation": operation,
        "timestamp": datetime.datetime.now().isoformat(timespec="microseconds"),
        "status": "queued",
    }

    def action(entries):
        entries.append(entry)
        return request_id

    return _update(file_id, client_id, timeout, action)


def mark_request(file_id, request_id, client_id, status, timeout):
    def action(entries):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("request_id") == request_id:
                entry["status"] = status
                entry["completed_at"] = datetime.datetime.now().isoformat(timespec="microseconds")
                break

    _update(file_id, client_id, timeout, action)
