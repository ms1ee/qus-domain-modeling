"""Operation queue records stored as JSON files in temp/.

Each operation creates a uniquely named queue file recording the client ID,
request timestamp, operation type and target. The file stays in temp/ after
the operation completes, with its status updated.
"""
import os
import time

from distributed_fs import paths
from distributed_fs.config import load_json, save_json


def enqueue_operation(client_id, operation, target, username):
    os.makedirs(paths.TEMP_DIR, exist_ok=True)
    name = f"queue_{time.time_ns()}_{os.getpid()}_{client_id}_{operation.lower()}.json"
    path = os.path.join(paths.TEMP_DIR, name)
    record = {
        "client_id": client_id,
        "pid": os.getpid(),
        "user": username,
        "request_timestamp": time.time(),
        "operation": operation,
        "target": target,
        "status": "queued",
    }
    save_json(path, record)
    return path


def complete_operation(path, status):
    try:
        record = load_json(path, {})
        record["status"] = status
        record["completed_timestamp"] = time.time()
        save_json(path, record)
    except OSError:
        pass
