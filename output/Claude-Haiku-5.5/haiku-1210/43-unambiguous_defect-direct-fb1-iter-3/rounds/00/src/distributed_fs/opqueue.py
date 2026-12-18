"""Operation queue files kept in temp/ (they remain after completion)."""
import os
import time

from distributed_fs.jsonio import read_json, write_json
from distributed_fs.paths import TEMP_DIR


def record_operation(client_id, username, operation, target):
    """Create a queue file recording the request and return its path."""
    name = f"queue_{time.time_ns()}_{client_id}_{operation.lower()}.json"
    path = os.path.join(TEMP_DIR, name)
    write_json(path, {
        "client_id": client_id,
        "username": username,
        "timestamp": time.time(),
        "operation": operation,
        "target": target,
        "status": "pending",
    })
    return path


def complete_operation(path, status):
    data = read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    data["status"] = status
    data["completed"] = time.time()
    try:
        write_json(path, data)
    except OSError:
        pass
