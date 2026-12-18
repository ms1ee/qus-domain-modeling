"""Operation queue files stored in temp/ (queue_<file>.json).

Queue files are kept after an operation completes so that the history of
requests can be inspected.
"""
import os
import re

from distributed_fs import paths
from distributed_fs.fileutil import read_json, write_json

MAX_QUEUE_ENTRIES = 100


def queue_path(file_key):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", file_key)
    return os.path.join(paths.TEMP_DIR, f"queue_{safe}.json")


def enqueue(file_key, client_id, request):
    """Append a queued request entry for the given file."""
    path = queue_path(file_key)
    entries = read_json(path, [])
    if not isinstance(entries, list):
        entries = []
    entries.append({
        "request_id": request.request_id,
        "client_id": client_id,
        "request_timestamp": request.timestamp,
        "operation_type": request.operation_type,
        "status": "queued",
    })
    write_json(path, entries[-MAX_QUEUE_ENTRIES:])


def complete(file_key, request_id, status):
    """Update the status of a previously queued request."""
    path = queue_path(file_key)
    entries = read_json(path, [])
    if not isinstance(entries, list):
        return
    for entry in entries:
        if isinstance(entry, dict) and entry.get("request_id") == request_id:
            entry["status"] = status
    write_json(path, entries)
