"""Operation queue records kept as JSON files in temp/. They remain after completion."""
import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.config import read_json, write_json


def enqueue(client_id, operation_type, target_file, parameters=None):
    """Record a queued operation and return the path of its queue file."""
    stamp = time.time()
    name = f"op_{int(stamp * 1000)}_{client_id}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(paths.TEMP_DIR, name)
    write_json(path, {
        "client_id": client_id,
        "request_timestamp": stamp,
        "request_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stamp)),
        "operation_type": operation_type,
        "target_file": target_file,
        "parameters": parameters or {},
        "status": "queued",
    })
    return path


def complete(path, status):
    """Update the status of a queue record once the operation has finished."""
    record = read_json(path, {})
    record["status"] = status
    record["completed_at"] = time.time()
    write_json(path, record)
