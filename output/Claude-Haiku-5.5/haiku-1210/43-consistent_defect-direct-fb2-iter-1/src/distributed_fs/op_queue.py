"""Operation queue files in temp/ (queue_<filename>.json).

Each file request appends an entry recording client ID, request timestamp
and operation type. Queue files remain in temp/ after the operation completes.
"""

import os
import time

from distributed_fs import config
from distributed_fs.config import load_json, save_json
from distributed_fs.locking import file_lock

LOCK_TIMEOUT = 5.0


def queue_path(identifier):
    """Return the path of the queue file for a file identifier."""
    return os.path.join(config.TEMP_DIR, "queue_%s.json" % identifier)


def record_operation(identifier, client_id, operation, username=None):
    """Append a request entry to the queue file of identifier; return the entry."""
    os.makedirs(config.TEMP_DIR, exist_ok=True)
    path = queue_path(identifier)
    entry = {
        "client_id": client_id,
        "user": username,
        "timestamp": time.time(),
        "operation": operation,
    }
    with file_lock("queue_%s" % identifier, exclusive=True, timeout=LOCK_TIMEOUT):
        data = load_json(path, {"file": identifier, "entries": []})
        if not isinstance(data, dict):
            data = {"file": identifier, "entries": []}
        entries = data.get("entries")
        if not isinstance(entries, list):
            entries = []
        entries.append(entry)
        data["file"] = identifier
        data["entries"] = entries
        save_json(path, data)
    return entry


def read_queue(identifier):
    """Return the list of queue entries recorded for identifier."""
    with file_lock("queue_%s" % identifier, exclusive=False, timeout=LOCK_TIMEOUT):
        data = load_json(queue_path(identifier), {"entries": []})
    entries = data.get("entries", []) if isinstance(data, dict) else []
    return entries if isinstance(entries, list) else []
