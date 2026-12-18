"""Operation queue records stored as JSON files in temp/."""

import os
import time
import uuid

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR


def enqueue(client_id, operation_type, target_file):
    """Create a queue record for a request and return its path. Records stay in temp/."""
    timestamp = time.time()
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(timestamp))
    name = (f"queue_{stamp}_{int(timestamp * 1000000)}_{client_id}_"
            f"{uuid.uuid4().hex[:8]}.json")
    path = os.path.join(TEMP_DIR, name)
    write_json(path, {
        "client_id": client_id,
        "request_timestamp": timestamp,
        "operation_type": operation_type,
        "target_file": target_file,
        "status": "PENDING",
    })
    return path


def complete(path, status):
    """Update a queue record with its final status."""
    entry = read_json(path, None)
    if not isinstance(entry, dict):
        return
    entry["status"] = status
    entry["completed_at"] = time.time()
    write_json(path, entry)
