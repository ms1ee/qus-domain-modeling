"""Operation queue files kept in temp/ as queue_<file_id>.json."""

import os
import time

from distributed_fs import config
from distributed_fs.fileio import load_json, save_json
from distributed_fs.locking import safe_name

MAX_ENTRIES = 200


def queue_path(file_id):
    return os.path.join(config.TEMP_DIR, f"queue_{safe_name(file_id)}.json")


def append(file_id, client_id, operation, status):
    """Record an operation (client id, timestamp, operation type, status)."""
    path = queue_path(file_id)
    entries = load_json(path, [])
    if not isinstance(entries, list):
        entries = []
    entries.append({
        "client_id": client_id,
        "timestamp": time.time(),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "operation": operation,
        "status": status,
    })
    save_json(path, entries[-MAX_ENTRIES:])


def read_entries(file_id):
    entries = load_json(queue_path(file_id), [])
    return entries if isinstance(entries, list) else []
