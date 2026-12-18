"""Operation queue files kept in temp/. They remain after completion."""
import os
import time
import uuid
from datetime import datetime

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR


def enqueue(client_id, operation, target):
    """Create a queue file recording the request. Returns its path."""
    now = time.time()
    stamp = time.strftime("%Y%m%d%H%M%S", time.localtime(now)) + f"{int((now % 1) * 1e6):06d}"
    name = f"queue_{stamp}_{client_id}_{operation}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(TEMP_DIR, name)
    write_json(path, {
        "queue_file": name,
        "client_id": client_id,
        "request_timestamp": datetime.now().isoformat(timespec="milliseconds"),
        "operation": operation,
        "target": target,
        "status": "pending",
    })
    return path


def complete(path, status):
    """Update the status of a queue file after the operation finishes."""
    data = read_json(path, None)
    if not isinstance(data, dict):
        return
    data["status"] = status
    data["completed_at"] = datetime.now().isoformat(timespec="milliseconds")
    write_json(path, data)
