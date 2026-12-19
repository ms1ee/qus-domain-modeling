"""Operation queue records stored in temp/.

Every mutating operation writes a queue file named
queue_<time_ns>_<client_id>_<operation>.json holding the client ID, request
timestamp, operation type and target. The record is updated with its final
status and kept in temp/ after the operation completes.
"""
import os
import time

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR


def enqueue(client_id, username, operation, target):
    """Create a pending queue record and return its path."""
    name = f"queue_{time.time_ns()}_{client_id}_{operation.lower()}.json"
    path = os.path.join(TEMP_DIR, name)
    write_json(path, {
        "client_id": client_id,
        "username": username,
        "operation": operation,
        "target": target,
        "request_time": time.time(),
        "status": "pending",
    })
    return path


def complete(path, status):
    record = read_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = status
    record["finish_time"] = time.time()
    write_json(path, record)
