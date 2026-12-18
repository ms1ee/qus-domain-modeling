"""Operation queue files stored in temp/.

Each mutating operation writes a queue record (client ID, request timestamp,
operation type, target). The record stays in temp/ after the operation completes;
its status is updated to DONE or FAILED.
"""
import os
import time
import uuid

from distributed_fs.config_store import read_json, write_json_atomic
from distributed_fs.paths import TEMP_DIR


def enqueue(client_id, operation, target):
    """Create a queue record and return its path."""
    name = "queue_%d_%s_%s_%s.json" % (
        time.time_ns(),
        client_id,
        operation.lower(),
        uuid.uuid4().hex[:8],
    )
    path = os.path.join(TEMP_DIR, name)
    record = {
        "client_id": client_id,
        "request_timestamp": time.time(),
        "operation": operation,
        "target": target,
        "status": "PENDING",
    }
    write_json_atomic(path, record)
    return path


def mark_done(path, status):
    """Update the status of an existing queue record."""
    record = read_json(path, None)
    if not isinstance(record, dict):
        return
    record["status"] = status
    record["completed_timestamp"] = time.time()
    write_json_atomic(path, record)
