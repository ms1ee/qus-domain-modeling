"""Operation queue records stored as JSON files directly in temp/.

Files remain in temp/ after the operation completes.
"""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.config_manager import write_json


def enqueue(client_id, username, operation, target):
    ts = time.time()
    request_id = uuid.uuid4().hex
    entry = {
        "request_id": request_id,
        "client_id": str(client_id),
        "username": username,
        "timestamp": ts,
        "operation": operation,
        "target": target,
        "status": "pending",
    }
    name = f"queue_{int(ts * 1000)}_{client_id}_{request_id[:8]}.json"
    path = os.path.join(paths.TEMP_DIR, name)
    write_json(path, entry)
    return path, entry


def complete(path, entry, result):
    entry["status"] = "completed"
    entry["result"] = result
    entry["completed_at"] = time.time()
    write_json(path, entry)
