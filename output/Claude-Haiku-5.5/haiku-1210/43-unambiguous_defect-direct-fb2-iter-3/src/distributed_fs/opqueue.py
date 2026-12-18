"""Operation queue temporary files kept in temp/."""
import os
import re
import time

from distributed_fs.config import read_json, write_json
from distributed_fs.paths import TEMP_DIR


def enqueue(client_id, username, operation, target):
    """Create a queue record with client ID, request timestamp, operation and target."""
    safe_client = re.sub(r"[^A-Za-z0-9_.-]", "_", str(client_id))
    safe_op = re.sub(r"[^A-Za-z0-9_.-]", "_", str(operation))
    path = os.path.join(
        TEMP_DIR, f"queue_{time.time_ns()}_{safe_client}_{safe_op}.json"
    )
    write_json(
        path,
        {
            "client_id": client_id,
            "username": username,
            "timestamp": time.time(),
            "operation": operation,
            "target": target,
            "status": "PENDING",
        },
    )
    return path


def complete(path, status):
    """Mark a queue record as finished. The file remains in temp/."""
    data = read_json(path, {})
    if not isinstance(data, dict):
        data = {}
    data["status"] = status
    data["completed_at"] = time.time()
    write_json(path, data)
