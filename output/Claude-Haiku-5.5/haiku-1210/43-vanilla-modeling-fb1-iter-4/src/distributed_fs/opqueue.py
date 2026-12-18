"""Operation queue files stored in temp/queue_<file>.json.

Each entry records client ID, timestamp, operation type and status.
Queue files remain in temp/ after the operation completes.
"""
import os
import time

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.locking import FileLock, sanitize_name
from distributed_fs.paths import TEMP_DIR

MAX_ENTRIES = 200


def queue_path(file_id):
    """Return the queue file path for a file identifier."""
    return os.path.join(TEMP_DIR, "queue_%s.json" % sanitize_name(file_id))


def record(file_id, client_id, operation, status):
    """Append an entry to the queue file of file_id."""
    lock = FileLock("queue_" + file_id, owner=client_id)
    if not lock.acquire(wait_seconds=5.0):
        return False
    try:
        path = queue_path(file_id)
        entries = read_json(path, [])
        if not isinstance(entries, list):
            entries = []
        entries.append({
            "client_id": client_id,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "status": status,
        })
        write_json(path, entries[-MAX_ENTRIES:])
        return True
    finally:
        lock.release()
