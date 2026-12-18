"""Per-file operation queue files kept in temp/ (queue_<file>.queue)."""

import os
import time
import uuid

from distributed_fs.errors import FSError
from distributed_fs.filelock import FileLock
from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import queue_file, queue_lock_file

MAX_ENTRIES = 100
QUEUE_BUSY_MESSAGE = "Operation queue is busy, please retry later."


def _lock(file_id):
    return FileLock(queue_lock_file(file_id), os.getpid(), wait=5.0,
                    busy_message=QUEUE_BUSY_MESSAGE)


def enqueue(file_id, client_id, operation):
    """Record a pending operation; returns its request ID."""
    request_id = uuid.uuid4().hex
    entry = {
        "request_id": request_id,
        "client_id": client_id,
        "timestamp": time.time(),
        "operation": operation,
        "status": "pending",
    }
    with _lock(file_id):
        path = queue_file(file_id)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append(entry)
        write_json(path, entries[-MAX_ENTRIES:])
    return request_id


def complete(file_id, request_id, status="done"):
    """Mark an operation as finished; the queue file is kept afterwards."""
    try:
        with _lock(file_id):
            path = queue_file(file_id)
            entries = read_json(path, [])
            if not isinstance(entries, list):
                return
            for entry in entries:
                if entry.get("request_id") == request_id:
                    entry["status"] = status
                    entry["completed_at"] = time.time()
            write_json(path, entries)
    except FSError:
        pass
