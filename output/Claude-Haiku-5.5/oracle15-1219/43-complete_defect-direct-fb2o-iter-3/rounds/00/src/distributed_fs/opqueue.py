"""Operation queue files kept in temp/ (they remain after the operation)."""

import os
import time
import uuid

from distributed_fs import fsutil, paths


def enqueue(client_id, username, operation, target):
    """Write a queue record for a new operation and return its path."""
    now = time.time()
    name = f"queue_{int(now * 1000)}_{client_id}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(paths.TEMP_DIR, name)
    fsutil.write_json(path, {
        "client_id": client_id,
        "request_timestamp": now,
        "request_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "user": username,
        "operation": operation,
        "target": target,
        "status": "PENDING",
    })
    return path


def complete(path, status):
    """Update the status of a queue record."""
    data = fsutil.read_json(path, {})
    data["status"] = status
    data["completed_timestamp"] = time.time()
    fsutil.write_json(path, data)
