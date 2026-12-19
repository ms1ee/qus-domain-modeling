"""Operation queue records stored as JSON files in temp/.

Each operation creates its own uniquely named queue file in temp/ recording the
client ID, request timestamp, and operation type. Files remain in temp/ after completion.
"""
import os
import time
import uuid

from distributed_fs.paths import TEMP_DIR
from distributed_fs.store import load_json, save_json


def enqueue(client_id, operation, target, params=None):
    """Create an operation queue file and return its path."""
    now = time.time()
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
    name = f"queue_{time.time_ns()}_{client_id}_{operation}_{uuid.uuid4().hex[:8]}.json"
    path = os.path.join(TEMP_DIR, name)
    save_json(path, {
        "client_id": client_id,
        "request_time": now,
        "request_timestamp": timestamp,
        "timestamp": timestamp,
        "operation": operation,
        "operation_type": operation,
        "target": target,
        "params": params or {},
        "status": "QUEUED",
        "message": "",
    })
    return path


def mark(path, status, message=""):
    """Update the status of a queued operation."""
    record = load_json(path, {})
    record["status"] = status
    record["message"] = message
    record["completed_time"] = time.time()
    save_json(path, record)
