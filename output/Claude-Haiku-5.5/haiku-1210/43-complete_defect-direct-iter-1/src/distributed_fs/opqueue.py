"""Operation queue files kept in temp/. They remain after the operation completes."""

import os
import time
import uuid

from distributed_fs import paths
from distributed_fs.json_store import read_json, write_json


def enqueue(session_id, client_id, operation, target):
    """Create a queue record for an operation and return its file path."""
    requested = time.time()
    op_id = f"{int(requested * 1000):015d}_{uuid.uuid4().hex[:8]}"
    path = os.path.join(paths.TEMP_DIR, f"op_{op_id}.json")
    write_json(path, {
        "op_id": op_id,
        "session_id": session_id,
        "client_id": client_id,
        "request_timestamp": requested,
        "operation": operation,
        "target": target,
        "status": "pending",
    })
    return path


def complete(path, status):
    """Update the status of a queue record."""
    record = read_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = status
    record["completed_timestamp"] = time.time()
    write_json(path, record)
