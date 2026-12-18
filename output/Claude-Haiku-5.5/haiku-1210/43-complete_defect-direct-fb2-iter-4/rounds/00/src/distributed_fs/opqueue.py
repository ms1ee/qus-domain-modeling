"""Operation queue records kept as JSON files in temp/."""

import os
import time

from distributed_fs.config import TEMP_DIR, read_json, write_json_atomic


def record(client_id, operation, target):
    """Create a pending queue record and return its path."""
    path = os.path.join(TEMP_DIR, f"op_{time.time_ns()}_{os.getpid()}.json")
    write_json_atomic(path, {
        "client_id": client_id,
        "request_time": time.time(),
        "operation": operation,
        "target": target,
        "pid": os.getpid(),
        "status": "pending",
    })
    return path


def complete(path, status="done"):
    data = read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    data["status"] = status
    data["finish_time"] = time.time()
    write_json_atomic(path, data)
