"""Operation queue records kept as JSON files in temp/.

Each record is a queue file in temp/ that stores the client ID, request timestamp,
operation type, target file and status. Records remain after the operation completes.
"""

import os
import time

from distributed_fs.config import TEMP_DIR, read_json, write_json_atomic


def record(client_id, operation, target):
    """Create a pending queue record in temp/ and return its path."""
    now = time.time()
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
    path = os.path.join(
        TEMP_DIR, f"queue_{client_id}_{time.time_ns()}_{os.getpid()}.json"
    )
    write_json_atomic(path, {
        "client_id": client_id,
        "timestamp": timestamp,
        "request_timestamp": now,
        "request_time": now,
        "operation": operation,
        "operation_type": operation,
        "target": target,
        "pid": os.getpid(),
        "status": "pending",
        "queue_file": os.path.basename(path),
    })
    return path


def complete(path, status="done"):
    """Update a queue record with its final status and finish time."""
    data = read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    data["status"] = status
    data["finish_time"] = time.time()
    write_json_atomic(path, data)
