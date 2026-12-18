"""Per-file operation queue files stored in temp/ (queue_<identifier>.json)."""
import os
import time

from distributed_fs.jsonio import load_json, save_json
from distributed_fs.locking import FileLock, safe_name
from distributed_fs.paths import TEMP_DIR

MAX_QUEUE_ENTRIES = 100


def queue_file_path(identifier):
    return os.path.join(TEMP_DIR, f"queue_{safe_name(identifier)}.json")


def record_operation(identifier, client_id, operation, status="completed"):
    """Append an operation record (client ID, timestamp, operation) to the file's queue."""
    path = queue_file_path(identifier)
    with FileLock(f"queue_{identifier}"):
        entries = load_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append({
            "client_id": client_id,
            "timestamp": round(time.time(), 3),
            "operation": operation,
            "status": status,
        })
        save_json(path, entries[-MAX_QUEUE_ENTRIES:])
