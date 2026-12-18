"""Operation queue records kept in temp/. Records remain after completion."""

import os
import time
import uuid

from distributed_fs.jsonstore import read_json, write_json
from distributed_fs.paths import TEMP_DIR


def begin(client_id, username, operation, target):
    """Create a PENDING queue record and return its path."""
    now = time.time()
    op_id = f"{int(now * 1000)}_{client_id}_{uuid.uuid4().hex[:8]}"
    path = os.path.join(TEMP_DIR, f"queue_{op_id}.json")
    record = {
        "op_id": op_id,
        "client_id": str(client_id),
        "username": username,
        "timestamp": now,
        "requested_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
        "operation": operation,
        "target": target,
        "status": "PENDING",
    }
    write_json(path, record)
    return path


def complete(path, status):
    """Update a queue record with its final status."""
    record = read_json(path, {})
    if not isinstance(record, dict):
        record = {}
    record["status"] = status
    record["completed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    write_json(path, record)
